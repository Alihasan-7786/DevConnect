"""DevConnect API: private project workspace with email OTP authentication."""
from __future__ import annotations

import hashlib
import hmac
import ipaddress
import os
import secrets
import smtplib
from datetime import datetime, timedelta, timezone
from dotenv import load_dotenv
load_dotenv()
from email.message import EmailMessage
from typing import Generator, Optional

from fastapi import Depends, FastAPI, HTTPException, Request, status
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from slowapi.util import get_remote_address
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from jose import JWTError, jwt
from pydantic import BaseModel, EmailStr, Field, ConfigDict
from pwdlib import PasswordHash
from sqlalchemy import (Boolean, DateTime, ForeignKey, Integer, String, Text,
                        create_engine, func, select, event)
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, relationship, sessionmaker, selectinload

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./devconnect.db")
ENVIRONMENT = os.getenv("ENVIRONMENT", "production").strip().lower()
SECRET_KEY = os.getenv("SECRET_KEY", "").strip()
OTP_PEPPER = os.getenv("OTP_PEPPER", "").strip()
if len(SECRET_KEY) < 32:
    raise RuntimeError("SECRET_KEY must be configured with at least 32 characters in backend/.env")
if len(OTP_PEPPER) < 32:
    raise RuntimeError("OTP_PEPPER must be configured separately with at least 32 characters in backend/.env")

ALGORITHM = "HS256"
ACCESS_TOKEN_MINUTES = int(os.getenv("ACCESS_TOKEN_MINUTES", "30"))
OTP_TTL_MINUTES = 5
OTP_RESEND_SECONDS = 60
OTP_MAX_ATTEMPTS = 5
password_hasher = PasswordHash.recommended()
development_otps: dict[tuple[str, str], tuple[str, datetime]] = {}

connect_args = {"check_same_thread": False} if DATABASE_URL.startswith("sqlite") else {}
engine = create_engine(DATABASE_URL, connect_args=connect_args, pool_pre_ping=True)
if DATABASE_URL.startswith("sqlite"):
    @event.listens_for(engine, "connect")
    def enable_sqlite_foreign_keys(dbapi_connection, _):
        cursor = dbapi_connection.cursor(); cursor.execute("PRAGMA foreign_keys=ON"); cursor.close()
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)

class Base(DeclarativeBase): pass

class User(Base):
    __tablename__ = "users"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(512))
    email_verified: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    projects: Mapped[list["Project"]] = relationship(back_populates="owner", cascade="all, delete-orphan", passive_deletes=True)

class EmailOTP(Base):
    __tablename__ = "email_otps"
    id: Mapped[int] = mapped_column(primary_key=True)
    email: Mapped[str] = mapped_column(String(255), index=True)
    code_hash: Mapped[str] = mapped_column(String(64))
    purpose: Mapped[str] = mapped_column(String(20), default="login")
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    consumed: Mapped[bool] = mapped_column(Boolean, default=False)

class Project(Base):
    __tablename__ = "projects"
    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str] = mapped_column(Text, default="")
    color: Mapped[str] = mapped_column(String(20), default="#6c63ff")
    status: Mapped[str] = mapped_column(String(20), default="active")
    owner_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    owner: Mapped[User] = relationship(back_populates="projects")
    tasks: Mapped[list["Task"]] = relationship(back_populates="project", cascade="all, delete-orphan", passive_deletes=True)

class Task(Base):
    __tablename__ = "tasks"
    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(180))
    description: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="todo")
    priority: Mapped[str] = mapped_column(String(20), default="medium")
    due_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id", ondelete="CASCADE"), index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    project: Mapped[Project] = relationship(back_populates="tasks")

limiter = Limiter(key_func=get_remote_address)

app = FastAPI(
    title="DevConnect API",
    version="2.0.0",
    description="Private project and task workspace API"
)

app.state.limiter = limiter
app.add_exception_handler(
    RateLimitExceeded,
    _rate_limit_exceeded_handler
)

origins = [x.strip() for x in os.getenv("CORS_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if x.strip()]
app.add_middleware(CORSMiddleware, allow_origins=origins, allow_credentials=True, allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"], allow_headers=["Authorization", "Content-Type"])
bearer = HTTPBearer(auto_error=False)

def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try: yield db
    finally: db.close()

def hash_password(password: str) -> str:
    return password_hasher.hash(password)  # pwdlib Argon2id; salt is generated per password.

def verify_password(password: str, encoded: str) -> bool:
    try: return password_hasher.verify(password, encoded)
    except Exception: return False

def otp_digest(email: str, code: str) -> str:
    return hmac.new(OTP_PEPPER.encode(), f"{email}:{code}".encode(), hashlib.sha256).hexdigest()

def send_email_otp(email: str, code: str, purpose: str) -> None:
    host = os.getenv("SMTP_HOST")
    if not host:
        if ENVIRONMENT == "development":
            development_otps[(email, purpose)] = (code, datetime.now(timezone.utc) + timedelta(minutes=OTP_TTL_MINUTES))
            return
        raise HTTPException(503, "Email delivery is not configured. Set SMTP settings in backend/.env.")
    msg = EmailMessage(); msg["Subject"] = "Your DevConnect verification code"; msg["From"] = os.getenv("SMTP_FROM", os.getenv("SMTP_USER", "")); msg["To"] = email
    msg.set_content(f"Your DevConnect {purpose} code is {code}. It expires in {OTP_TTL_MINUTES} minutes. If you did not request this, ignore this email.")
    with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=15) as server:
        server.starttls()
        user, password = os.getenv("SMTP_USER"), os.getenv("SMTP_PASSWORD")
        if user and password: server.login(user, password)
        server.send_message(msg)

def issue_otp(db: Session, email: str, purpose: str):
    now = datetime.now(timezone.utc)
    previous = db.scalar(select(EmailOTP).where(EmailOTP.email == email, EmailOTP.purpose == purpose, EmailOTP.consumed.is_(False)).order_by(EmailOTP.created_at.desc()))
    if previous:
        created = previous.created_at.replace(tzinfo=timezone.utc) if previous.created_at.tzinfo is None else previous.created_at
        if (now-created).total_seconds() < OTP_RESEND_SECONDS:
            raise HTTPException(429, "Please wait before requesting another code.")
        previous.consumed = True
    code = f"{secrets.randbelow(1_000_000):06d}"
    row = EmailOTP(email=email, code_hash=otp_digest(email, code), purpose=purpose, expires_at=now+timedelta(minutes=OTP_TTL_MINUTES))
    db.add(row); db.commit()
    try: send_email_otp(email, code, purpose)
    except HTTPException:
        db.delete(row); db.commit()
        raise
    except (smtplib.SMTPException, OSError) as exc:
        db.delete(row); db.commit()
        raise HTTPException(503, "OTP email delivery failed. Check the SMTP configuration and try again.") from exc

def local_development_otp(request: Request, email: EmailStr, purpose: str = "auto"):
    client_host = request.client.host if request.client else ""
    try:
        is_loopback = ipaddress.ip_address(client_host).is_loopback
    except ValueError:
        is_loopback = client_host == "localhost"
    if ENVIRONMENT != "development" or not is_loopback:
        raise HTTPException(404, "Not found")
    if purpose not in {"auto", "verification", "login"}:
        raise HTTPException(422, "Invalid OTP purpose")
    normalized_email = str(email).strip().lower()
    purposes = ("login", "verification") if purpose == "auto" else (purpose,)
    now = datetime.now(timezone.utc)
    entry = None
    for item in purposes:
        candidate = development_otps.get((normalized_email, item))
        if candidate and candidate[1] <= now:
            development_otps.pop((normalized_email, item), None)
        elif candidate:
            entry = candidate
            break
    if not entry:
        raise HTTPException(404, "No local development code is available")
    code, expires_at = entry
    return {"code": code, "expires_at": expires_at.isoformat()}

app.add_api_route(
    "/api/auth/dev/otp",
    local_development_otp,
    methods=["GET"],
    include_in_schema=False,
)

def create_token(user_id: int) -> str:
    now = datetime.now(timezone.utc)
    return jwt.encode({"sub": str(user_id), "iat": now, "exp": now+timedelta(minutes=ACCESS_TOKEN_MINUTES), "type": "access"}, SECRET_KEY, algorithm=ALGORITHM)

def current_user(credentials: HTTPAuthorizationCredentials | None = Depends(bearer), db: Session = Depends(get_db)) -> User:
    unauthorized = HTTPException(401, "Invalid or expired session", headers={"WWW-Authenticate": "Bearer"})
    if not credentials: raise unauthorized
    try:
        payload = jwt.decode(credentials.credentials, SECRET_KEY, algorithms=[ALGORITHM])
        if payload.get("type") != "access": raise unauthorized
        user_id = int(payload["sub"])
    except (JWTError, KeyError, TypeError, ValueError): raise unauthorized
    user = db.get(User, user_id)
    if not user or not user.email_verified: raise unauthorized
    return user

class RegisterIn(BaseModel):
    name: str = Field(min_length=2, max_length=100)
    email: EmailStr
    password: str = Field(min_length=10, max_length=128)
class OTPRequest(BaseModel): email: EmailStr
class OTPVerify(BaseModel): email: EmailStr; code: str = Field(pattern=r"^\d{6}$")
class ProjectIn(BaseModel):
    name: str = Field(min_length=2, max_length=120); description: str = Field(default="", max_length=2000); color: str = Field(default="#6c63ff", pattern=r"^#[0-9a-fA-F]{6}$"); status: str = Field(default="active", pattern=r"^(active|completed|archived)$")
class ProjectUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=2, max_length=120); description: Optional[str] = Field(default=None, max_length=2000); color: Optional[str] = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$"); status: Optional[str] = Field(default=None, pattern=r"^(active|completed|archived)$")
class TaskIn(BaseModel):
    title: str = Field(min_length=2, max_length=180); description: str = Field(default="", max_length=3000); priority: str = Field(default="medium", pattern=r"^(low|medium|high)$"); status: str = Field(default="todo", pattern=r"^(todo|in_progress|done)$"); due_date: Optional[datetime] = None
class TaskUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=2, max_length=180); description: Optional[str] = Field(default=None, max_length=3000); priority: Optional[str] = Field(default=None, pattern=r"^(low|medium|high)$"); status: Optional[str] = Field(default=None, pattern=r"^(todo|in_progress|done)$"); due_date: Optional[datetime] = None

def user_out(u): return {"id":u.id,"name":u.name,"email":u.email}
def project_dict(p: Project):
    total=len(p.tasks); done=sum(t.status=="done" for t in p.tasks)
    return {"id":p.id,"name":p.name,"description":p.description,"color":p.color,"status":p.status,"created_at":p.created_at.isoformat(),"task_count":total,"completed_count":done,"progress":round(done/total*100) if total else 0}
def task_dict(t: Task):
    return {"id":t.id,"title":t.title,"description":t.description,"status":t.status,"priority":t.priority,"due_date":t.due_date.isoformat() if t.due_date else None,"project_id":t.project_id,"project_name":t.project.name,"created_at":t.created_at.isoformat()}

@app.get("/api/health")
def health(): return {"status":"ok","service":"DevConnect API"}

@app.post("/api/auth/register", status_code=202)
@limiter.limit("5/hour")
def register(
    request: Request,
    data: RegisterIn,
    db: Session = Depends(get_db)
):
    email = str(data.email).strip().lower()

    if db.scalar(select(User.id).where(User.email == email)):
        raise HTTPException(409, "An account with this email already exists")

    user = User(
        name=data.name.strip(),
        email=email,
        password_hash=hash_password(data.password),
        email_verified=False
    )

    db.add(user)
    created_user_id = None

    try:
        db.commit()
        db.refresh(user)
        created_user_id = user.id
        issue_otp(db, email, "verification")

    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "An account with this email already exists")

    except HTTPException:
        db.rollback()
        if created_user_id is not None:
            created_user = db.get(User, created_user_id)
            if created_user is not None and not created_user.email_verified:
                db.delete(created_user)
                db.commit()
        raise

    except Exception:
        db.rollback()

        # Remove only the unverified account created by this request. Never
        # delete another request's account based solely on the email address.
        if created_user_id is not None:
            created_user = db.get(User, created_user_id)
            if created_user is not None and not created_user.email_verified:
                db.delete(created_user)
                db.commit()

        raise

    return {
        "message": "Verification code is available through the local development workflow." if ENVIRONMENT == "development" and not os.getenv("SMTP_HOST") else "Verification code sent. Verify your email to activate your account.",
        "email": email,
        "development_code_available": ENVIRONMENT == "development" and not os.getenv("SMTP_HOST")
    }


@app.post("/api/auth/verify-email")
@limiter.limit("10/15minutes")
def verify_email(request: Request, data: OTPVerify, db: Session=Depends(get_db)):
    email=str(data.email).lower(); now=datetime.now(timezone.utc)
    row=db.scalar(select(EmailOTP).where(EmailOTP.email==email,EmailOTP.purpose=="verification",EmailOTP.consumed.is_(False)).order_by(EmailOTP.created_at.desc()))
    if not row: raise HTTPException(400,"Invalid or expired verification code")
    expires=row.expires_at.replace(tzinfo=timezone.utc) if row.expires_at.tzinfo is None else row.expires_at
    if expires < now or row.attempts >= OTP_MAX_ATTEMPTS:
        row.consumed=True
        development_otps.pop((email, "verification"), None)
        db.commit()
        raise HTTPException(400,"Invalid or expired verification code")
    row.attempts += 1
    if not hmac.compare_digest(row.code_hash,otp_digest(email,data.code)):
        if row.attempts >= OTP_MAX_ATTEMPTS:
            row.consumed=True
            development_otps.pop((email, "verification"), None)
        db.commit(); raise HTTPException(400,"Invalid or expired verification code")
    user=db.scalar(select(User).where(User.email==email))
    if not user:
        row.consumed=True
        development_otps.pop((email, "verification"), None)
        db.commit()
        raise HTTPException(400,"Invalid or expired verification code")
    row.consumed=True; user.email_verified=True; db.commit()
    development_otps.pop((email, "verification"), None)
    return {"message":"Email verified. You can now sign in using an email code."}

@app.post("/api/auth/verify-email/request")
@limiter.limit("3/15minutes")
def request_verification_otp(request: Request, data: OTPRequest, db: Session=Depends(get_db)):
    email=str(data.email).strip().lower()
    user=db.scalar(select(User).where(User.email==email,User.email_verified.is_(False)))
    if user: issue_otp(db,email,"verification")
    return {"message":"If the account is awaiting verification, a new code has been sent.","development_code_available":ENVIRONMENT == "development" and not os.getenv("SMTP_HOST")}

@app.post("/api/auth/otp/request")
@limiter.limit("3/15minutes")
def request_login_otp(request: Request, data: OTPRequest, db: Session=Depends(get_db)):
    email=str(data.email).strip().lower(); user=db.scalar(select(User).where(User.email==email))
    if user and not user.email_verified:
        issue_otp(db,email,"verification")
    elif user:
        issue_otp(db,email,"login")
    return {"message":"If the account is verified, a sign-in code has been sent.","development_code_available":ENVIRONMENT == "development" and not os.getenv("SMTP_HOST")}

@app.post("/api/auth/otp/verify")
@limiter.limit("10/15minutes")
def verify_login_otp(request: Request, data: OTPVerify, db: Session=Depends(get_db)):
    email=str(data.email).lower(); now=datetime.now(timezone.utc)
    row=db.scalar(select(EmailOTP).where(EmailOTP.email==email,EmailOTP.purpose=="login",EmailOTP.consumed.is_(False)).order_by(EmailOTP.created_at.desc()))
    purpose = "login"
    if not row:
        row=db.scalar(select(EmailOTP).where(EmailOTP.email==email,EmailOTP.purpose=="verification",EmailOTP.consumed.is_(False)).order_by(EmailOTP.created_at.desc()))
        purpose = "verification"
    if not row: raise HTTPException(401,"Invalid or expired code")
    expires=row.expires_at.replace(tzinfo=timezone.utc) if row.expires_at.tzinfo is None else row.expires_at
    row.attempts += 1
    valid=expires >= now and row.attempts <= OTP_MAX_ATTEMPTS and hmac.compare_digest(row.code_hash,otp_digest(email,data.code))
    if not valid:
        if row.attempts >= OTP_MAX_ATTEMPTS or expires < now:
            row.consumed=True
            development_otps.pop((email, purpose), None)
        db.commit(); raise HTTPException(401,"Invalid or expired code")
    if purpose == "verification":
        user=db.scalar(select(User).where(User.email==email,User.email_verified.is_(False)))
        row.consumed=True
        if user:
            user.email_verified=True
        db.commit()
        development_otps.pop((email, "verification"), None)
        if not user: raise HTTPException(401,"Invalid or expired code")
        return {"email_verified":True,"message":"Email verified. Request a sign-in code to continue."}
    user=db.scalar(select(User).where(User.email==email,User.email_verified.is_(True)))
    row.consumed=True; db.commit()
    if not user: raise HTTPException(401,"Invalid or expired code")
    development_otps.pop((email, "login"), None)
    return {"access_token":create_token(user.id),"token_type":"bearer","user":user_out(user)}

@app.get("/api/auth/me")
def me(user: User=Depends(current_user)): return user_out(user)

@app.get("/api/dashboard")
def dashboard(user:User=Depends(current_user),db:Session=Depends(get_db)):
    projects=db.scalars(select(Project).where(Project.owner_id==user.id).options(selectinload(Project.tasks)).order_by(Project.created_at.desc())).all()
    tasks=db.scalars(select(Task).join(Project).where(Project.owner_id==user.id).options(selectinload(Task.project)).order_by(Task.created_at.desc()).limit(6)).all()
    total=db.scalar(select(func.count(Task.id)).join(Project).where(Project.owner_id==user.id)) or 0
    completed=db.scalar(select(func.count(Task.id)).join(Project).where(Project.owner_id==user.id,Task.status=="done")) or 0
    progress=db.scalar(select(func.count(Task.id)).join(Project).where(Project.owner_id==user.id,Task.status=="in_progress")) or 0
    todo=total-completed-progress
    return {"projects":len(projects),"active_projects":sum(p.status=="active" for p in projects),"tasks":total,"completed_tasks":completed,"in_progress_tasks":progress,"todo_tasks":todo,"recent_tasks":[task_dict(t) for t in tasks],"recent_projects":[project_dict(p) for p in projects[:4]]}

@app.get("/api/projects")
def list_projects(user:User=Depends(current_user),db:Session=Depends(get_db)):
    ps=db.scalars(select(Project).where(Project.owner_id==user.id).options(selectinload(Project.tasks)).order_by(Project.created_at.desc())).all(); return [project_dict(p) for p in ps]
@app.post("/api/projects",status_code=201)
def create_project(data:ProjectIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    p=Project(**data.model_dump(),owner_id=user.id);db.add(p);db.commit();db.refresh(p);return project_dict(p)
def owned_project(project_id:int,user:User,db:Session):
    p=db.scalar(select(Project).where(Project.id==project_id,Project.owner_id==user.id).options(selectinload(Project.tasks)))
    if not p: raise HTTPException(404,"Project not found")
    return p
@app.get("/api/projects/{project_id}")
def get_project(project_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    p=owned_project(project_id,user,db);return {**project_dict(p),"tasks":[task_dict(t) for t in sorted(p.tasks,key=lambda x:x.created_at,reverse=True)]}
@app.patch("/api/projects/{project_id}")
def update_project(project_id:int,data:ProjectUpdate,user:User=Depends(current_user),db:Session=Depends(get_db)):
    p=owned_project(project_id,user,db); changes=data.model_dump(exclude_unset=True)
    if not changes: raise HTTPException(400,"No changes supplied")
    for k,v in changes.items():
        if v is not None: setattr(p,k,v)
    db.commit();db.refresh(p);return project_dict(p)
@app.delete("/api/projects/{project_id}",status_code=204)
def delete_project(project_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    p=owned_project(project_id,user,db);db.delete(p);db.commit();return None
@app.post("/api/projects/{project_id}/tasks",status_code=201)
def create_task(project_id:int,data:TaskIn,user:User=Depends(current_user),db:Session=Depends(get_db)):
    p=owned_project(project_id,user,db);t=Task(**data.model_dump(),project_id=p.id);db.add(t);db.commit();db.refresh(t);return task_dict(t)
@app.patch("/api/tasks/{task_id}")
def update_task(task_id:int,data:TaskUpdate,user:User=Depends(current_user),db:Session=Depends(get_db)):
    t=db.scalar(select(Task).join(Project).where(Task.id==task_id,Project.owner_id==user.id).options(selectinload(Task.project)))
    if not t: raise HTTPException(404,"Task not found")
    changes=data.model_dump(exclude_unset=True)
    if not changes: raise HTTPException(400,"No changes supplied")
    for k,v in changes.items(): setattr(t,k,v)
    db.commit();db.refresh(t);return task_dict(t)
@app.delete("/api/tasks/{task_id}",status_code=204)
def delete_task(task_id:int,user:User=Depends(current_user),db:Session=Depends(get_db)):
    t=db.scalar(select(Task).join(Project).where(Task.id==task_id,Project.owner_id==user.id))
    if not t: raise HTTPException(404,"Task not found")
    db.delete(t);db.commit();return None
