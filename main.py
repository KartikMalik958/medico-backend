from fastapi import FastAPI, HTTPException, Depends, status, Request
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import RedirectResponse, Response
from pydantic import BaseModel, EmailStr, field_validator
from pymongo import MongoClient
from passlib.context import CryptContext
from jose import JWTError, jwt
from datetime import datetime, timedelta
import os
from dotenv import load_dotenv
import logging
from openai import OpenAI
import httpx

# ============================================================================
# HARDCODED API KEY - Uncomment and paste your API key here if needed
# ============================================================================
# OPENAI_API_KEY_HARDCODED = "sk-proj-your-api-key-here"

# Load environment variables - explicitly load from .env file in current directory
env_path = os.path.join(os.path.dirname(__file__), '.env')
load_dotenv(dotenv_path=env_path, override=True)

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Initialize OpenAI client
# Priority: 1. Hardcoded (if uncommented), 2. Environment variable, 3. .env file
OPENAI_API_KEY = None

# Check for hardcoded API key first
try:
    if 'OPENAI_API_KEY_HARDCODED' in globals() and OPENAI_API_KEY_HARDCODED:
        OPENAI_API_KEY = OPENAI_API_KEY_HARDCODED
        logger.info("Using hardcoded OpenAI API key")
except NameError:
    pass

# If not hardcoded, try environment variable
if not OPENAI_API_KEY:
    OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
# Also try reading directly from .env file if not found
if not OPENAI_API_KEY and os.path.exists(env_path):
    try:
        with open(env_path, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                # Skip comments and empty lines
                if not line or line.startswith('#'):
                    continue
                if 'OPENAI_API_KEY' in line and '=' in line:
                    OPENAI_API_KEY = line.split('=', 1)[1].strip()
                    # Remove quotes if present
                    if OPENAI_API_KEY.startswith('"') and OPENAI_API_KEY.endswith('"'):
                        OPENAI_API_KEY = OPENAI_API_KEY[1:-1]
                    elif OPENAI_API_KEY.startswith("'") and OPENAI_API_KEY.endswith("'"):
                        OPENAI_API_KEY = OPENAI_API_KEY[1:-1]
                    logger.info("OpenAI API key loaded directly from .env file")
                    break
    except Exception as e:
        logger.error(f"Error reading .env file: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())

openai_client = None
if not OPENAI_API_KEY:
    logger.error("OPENAI_API_KEY not found in environment variables. Please check your .env file.")
    logger.error(f"Current working directory: {os.getcwd()}")
    logger.error(f"Looking for .env at: {env_path}")
    logger.error(f".env file exists: {os.path.exists(env_path)}")
else:
    logger.info(f"OpenAI API key loaded successfully (length: {len(OPENAI_API_KEY)})")
    try:
        openai_client = OpenAI(api_key=OPENAI_API_KEY)
        logger.info("OpenAI client initialized successfully")
    except Exception as e:
        logger.error(f"Failed to initialize OpenAI client: {str(e)}")
        openai_client = None

# Initialize FastAPI app
app = FastAPI(title="Medico Authentication API", version="1.0.0")

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=os.getenv("CORS_ORIGINS", "http://localhost:3000").split(","),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# MongoDB connection - Use your correct URI directly
MONGODB_URI = "mongodb+srv://kartikml420_db_user:lrgRxpzixAfC49BO@cluster0.w3i8zy8.mongodb.net/?appName=Cluster0"

client = MongoClient(MONGODB_URI)
db = client.Users
users_collection = db.plsplspls

# JWT configuration
JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "fallback-secret-key")
JWT_ALGORITHM = os.getenv("JWT_ALGORITHM", "HS256")
JWT_EXPIRATION_HOURS = int(os.getenv("JWT_EXPIRATION_HOURS", "24"))

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

# Security
security = HTTPBearer()

# Pydantic models
class UserSignup(BaseModel):
    email: EmailStr
    password: str
    
    @field_validator('password')
    @classmethod
    def validate_password(cls, v):
        if len(v) < 6:
            raise ValueError('Password must be at least 6 characters')
        return v

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserResponse(BaseModel):
    email: str
    isOnboardingComplete: bool = False
    created_at: datetime

class Token(BaseModel):
    access_token: str
    token_type: str

class LoginResponse(BaseModel):
    success: bool
    token: str
    user: UserResponse

class ChatMessage(BaseModel):
    message: str

class ChatResponse(BaseModel):
    response: str

# Utility functions
def hash_password(password: str) -> str:
    return pwd_context.hash(password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)

def create_access_token(data: dict) -> str:
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(hours=JWT_EXPIRATION_HOURS)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, JWT_SECRET_KEY, algorithm=JWT_ALGORITHM)
    return encoded_jwt

def verify_token(credentials: HTTPAuthorizationCredentials = Depends(security)):
    try:
        payload = jwt.decode(credentials.credentials, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
        email: str = payload.get("sub")
        if email is None:
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid authentication credentials",
                headers={"WWW-Authenticate": "Bearer"},
            )
        return email
    except JWTError:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid authentication credentials",
            headers={"WWW-Authenticate": "Bearer"},
        )

# API Routes
@app.get("/")
async def root():
    return {"message": "Medico Authentication API", "status": "running"}

@app.get("/api/chat/status")
async def chat_status():
    """Check if OpenAI API key is configured"""
    return {
        "openai_configured": bool(OPENAI_API_KEY and openai_client),
        "has_api_key": bool(OPENAI_API_KEY),
        "has_client": bool(openai_client),
        "api_key_length": len(OPENAI_API_KEY) if OPENAI_API_KEY else 0
    }

# Proxy endpoints for med backend
MED_BACKEND_URL = os.getenv("MED_BACKEND_URL", "http://localhost:8001")

@app.api_route("/api/med/{path:path}", methods=["GET", "POST", "PUT", "DELETE", "PATCH", "OPTIONS"])
async def proxy_med_backend(path: str, request: Request):
    """Proxy requests to med backend"""
    try:
        import httpx
        import json
        
        # Get the full URL path
        full_path = f"/api/{path}"
        
        # Get query parameters
        query_params = dict(request.query_params)
        
        # CRITICAL: Extract user email from JWT token if available
        user_email = None
        try:
            auth_header = request.headers.get("Authorization", "")
            if auth_header.startswith("Bearer "):
                token = auth_header.split("Bearer ")[1]
                payload = jwt.decode(token, JWT_SECRET_KEY, algorithms=[JWT_ALGORITHM])
                user_email = payload.get("sub")  # JWT 'sub' field contains the email
                logger.info(f"Extracted user email from JWT: {user_email}")
        except Exception as e:
            logger.warning(f"Could not extract user email from JWT: {e}")
        
        # Forward the request to med backend
        async with httpx.AsyncClient(timeout=30.0) as client:
            url = f"{MED_BACKEND_URL}{full_path}"
            
            # Forward headers (excluding host and connection, but preserve content-type for multipart)
            headers = {}
            content_type = None
            for key, value in request.headers.items():
                key_lower = key.lower()
                if key_lower not in ["host", "connection", "content-length"]:
                    headers[key] = value
                    if key_lower == "content-type":
                        content_type = value
            
            # Get request body if present
            body = None
            if request.method in ["POST", "PUT", "PATCH"]:
                try:
                    body = await request.body()
                    
                    # CRITICAL: If user_email is available and request is JSON, add username field
                    if user_email and content_type and "application/json" in content_type:
                        try:
                            body_json = json.loads(body.decode('utf-8'))
                            if "username" not in body_json:  # Only add if not already present
                                body_json["username"] = user_email
                                body = json.dumps(body_json).encode('utf-8')
                                logger.info(f"Added username={user_email} to request body")
                        except json.JSONDecodeError:
                            logger.warning("Could not parse request body as JSON, skipping username injection")
                except Exception as e:
                    logger.warning(f"Error reading request body: {str(e)}")
            
            # Forward the request - httpx will handle multipart/form-data correctly
            # when we pass the raw body with the correct content-type header
            response = await client.request(
                method=request.method,
                url=url,
                params=query_params,
                content=body,
                headers=headers,
                follow_redirects=True
            )
            
            # Return the response
            return Response(
                content=response.content,
                status_code=response.status_code,
                headers=dict(response.headers),
                media_type=response.headers.get("content-type", "application/json")
            )
    except httpx.ConnectError as e:
        logger.error(f"Could not connect to med backend at {MED_BACKEND_URL}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Medical backend is not running. Please start it on port 8001."
        )
    except Exception as e:
        logger.error(f"Error proxying to med backend: {str(e)}")
        import traceback
        logger.error(f"Traceback: {traceback.format_exc()}")
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Med backend error: {str(e)}"
        )

@app.post("/api/signup", response_model=dict)
async def signup(user: UserSignup):
    try:
        logger.info(f"Signup attempt for email: {user.email}")
        
        # Check if user already exists
        existing_user = users_collection.find_one({"email": user.email})
        if existing_user:
            logger.warning(f"Signup failed - user already exists: {user.email}")
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Email already registered"
            )
        
        # Hash password
        hashed_password = hash_password(user.password)
        
        # Create user document
        user_doc = {
            "email": user.email,
            "password": hashed_password,
            "isOnboardingComplete": False,
            "created_at": datetime.utcnow(),
            "updated_at": datetime.utcnow()
        }
        
        # Insert user into database
        result = users_collection.insert_one(user_doc)
        
        if result.inserted_id:
            logger.info(f"User created successfully: {user.email}")
            return {
                "success": True,
                "message": "Account created successfully",
                "user": {
                    "email": user.email,
                    "isOnboardingComplete": False
                }
            }
        else:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Failed to create user"
            )
            
    except HTTPException:
        raise
    except ValueError as e:
        # Handle validation errors
        logger.warning(f"Validation error for {user.email}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(e)
        )
    except Exception as e:
        logger.error(f"Signup error for {user.email}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )

@app.post("/api/login", response_model=LoginResponse)
async def login(user: UserLogin):
    try:
        logger.info(f"Login attempt for email: {user.email}")
        password_len_chars = len(user.password)
        password_len_bytes = len(user.password.encode('utf-8'))
        logger.info(f"Password received: {password_len_chars} chars, {password_len_bytes} bytes")
        logger.info(f"Password first 20 chars: {repr(user.password[:20])}")
        
        # Safety check - if password is somehow > 72 bytes, log it
        if password_len_bytes > 72:
            logger.error(f"ERROR: Password is {password_len_bytes} bytes! This should not happen for normal passwords!")
            logger.error(f"Full password (first 100 chars): {repr(user.password[:100])}")
        
        # Find user in database
        db_user = users_collection.find_one({"email": user.email})
        if not db_user:
            logger.warning(f"Login failed - user not found: {user.email}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password"
            )
        
        # Verify password (verify_password handles truncation internally)
        if not verify_password(user.password, db_user["password"]):
            logger.warning(f"Login failed - invalid password: {user.email}")
            raise HTTPException(
                status_code=status.HTTP_401_UNAUTHORIZED,
                detail="Invalid email or password"
            )
        
        # Create access token
        access_token = create_access_token(data={"sub": user.email})
        
        # Prepare user response
        user_response = UserResponse(
            email=db_user["email"],
            isOnboardingComplete=db_user.get("isOnboardingComplete", False),
            created_at=db_user["created_at"]
        )
        
        logger.info(f"Login successful: {user.email}")
        return LoginResponse(
            success=True,
            token=access_token,
            user=user_response
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Login error for {user.email}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )

@app.get("/api/me")
async def get_current_user(current_user_email: str = Depends(verify_token)):
    try:
        user = users_collection.find_one({"email": current_user_email})
        if not user:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="User not found"
            )
        
        return UserResponse(
            email=user["email"],
            isOnboardingComplete=user.get("isOnboardingComplete", False),
            created_at=user["created_at"]
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Get user error for {current_user_email}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )

@app.post("/api/complete-onboarding")
async def complete_onboarding(current_user_email: str = Depends(verify_token)):
    try:
        result = users_collection.update_one(
            {"email": current_user_email},
            {"$set": {"isOnboardingComplete": True, "updated_at": datetime.utcnow()}}
        )
        
        if result.modified_count:
            return {"success": True, "message": "Onboarding completed"}
        else:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Failed to complete onboarding"
            )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Complete onboarding error for {current_user_email}: {str(e)}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Internal server error"
        )

@app.post("/api/chat", response_model=ChatResponse)
async def chat(message: ChatMessage, current_user_email: str = Depends(verify_token)):
    try:
        logger.info(f"Chat endpoint called. OPENAI_API_KEY exists: {bool(OPENAI_API_KEY)}, openai_client exists: {bool(openai_client)}")
        
        if not OPENAI_API_KEY:
            logger.error("OpenAI API key not found")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="OpenAI API key not configured. Please check your .env file and restart the server."
            )
        
        if not openai_client:
            logger.error("OpenAI client not initialized")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="OpenAI client not initialized. Please check your API key and restart the server."
            )
        
        if not message.message or not message.message.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Message cannot be empty"
            )
        
        logger.info(f"Chat request from {current_user_email}: {message.message[:50]}...")
        
        # Get user data for context
        user = users_collection.find_one({"email": current_user_email})
        user_context = ""
        if user:
            user_context = f"User email: {current_user_email}. "
            if user.get("isOnboardingComplete"):
                user_context += "User has completed onboarding. "
        
        # Create system prompt for medical/healthcare assistance
        system_prompt = """You are Medico, a helpful AI health assistant for a medical/healthcare platform. 
        You assist users with:
        - Health-related questions and general medical information
        - Medication reminders and schedules
        - Understanding symptoms and when to seek medical attention
        - Appointment scheduling and preparation
        - Medical record explanations
        - General wellness and health tips
        
        Be friendly, professional, and empathetic. IMPORTANT: You are NOT a replacement for professional medical advice. 
        If asked about specific medical conditions, symptoms, or treatments:
        - Provide general educational information only
        - Always recommend consulting with a qualified healthcare professional
        - Never provide diagnoses or treatment recommendations
        - Encourage users to seek immediate medical attention for emergencies
        
        Keep responses concise, clear, and focused on health and wellness support."""
        
        # Call OpenAI API
        try:
            if not openai_client:
                raise HTTPException(
                    status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                    detail="OpenAI client not initialized"
                )
            response = openai_client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": f"{user_context}{message.message}"}
                ],
                max_tokens=500,
                temperature=0.7
            )
            
            ai_response = response.choices[0].message.content.strip()
            logger.info(f"Chat response generated successfully for {current_user_email}")
            
            return ChatResponse(response=ai_response)
            
        except Exception as e:
            logger.error(f"OpenAI API error: {str(e)}")
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=f"Error generating response: {str(e)}"
            )
            
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Chat error for {current_user_email}: {str(e)}")
        logger.error(f"Error type: {type(e).__name__}")
        import traceback
        logger.error(f"Traceback: {traceback.format_exc()}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Internal server error: {str(e)}"
        )

if __name__ == "__main__":
    import uvicorn
    port = int(os.getenv("PORT", 8000))
    uvicorn.run(app, host="0.0.0.0", port=port)