# Medico Backend API

A FastAPI-based authentication system with MongoDB integration for the Medico healthcare platform.

## Features

- **User Registration & Login**: Email/password authentication
- **JWT Token Authentication**: Secure token-based authentication
- **MongoDB Integration**: User data storage with MongoDB Atlas
- **Password Hashing**: Secure password storage using bcrypt
- **CORS Support**: Cross-origin resource sharing for frontend integration
- **Onboarding Flow**: Track user onboarding completion status

## Setup Instructions

### 1. Install Dependencies

```bash
cd backend
pip install -r requirements.txt
```

### 2. Environment Configuration

The `.env` file is already configured with your MongoDB URI. Make sure to update the JWT secret in production:

```env
MONGODB_URI=mongodb+srv://kartikmalik121_db_user:934Oyvody0DICFJr@cluster0.tctc3sg.mongodb.net/?retryWrites=true&w=majority&appName=Cluster0
JWT_SECRET_KEY=your-super-secret-jwt-key-change-this-in-production
JWT_ALGORITHM=HS256
JWT_EXPIRATION_HOURS=24
CORS_ORIGINS=http://localhost:3000,http://127.0.0.1:3000
```

### 3. Run the Server

```bash
python main.py
```

The API will be available at `http://localhost:8000`

## API Endpoints

### Authentication
- `POST /api/signup` - Create a new user account
- `POST /api/login` - Login with email and password
- `GET /api/me` - Get current user information (requires authentication)
- `POST /api/complete-onboarding` - Mark onboarding as complete (requires authentication)

### Health Check
- `GET /` - API health check

## API Documentation

Once the server is running, visit:
- Swagger UI: `http://localhost:8000/docs`
- ReDoc: `http://localhost:8000/redoc`

## Database Schema

### Users Collection
```json
{
  "_id": "ObjectId",
  "email": "user@example.com",
  "password": "hashed_password",
  "isOnboardingComplete": false,
  "created_at": "2024-01-01T00:00:00Z",
  "updated_at": "2024-01-01T00:00:00Z"
}
```

## Security Features

- Password hashing with bcrypt
- JWT token authentication
- CORS protection
- Input validation with Pydantic
- Error handling and logging

## Development

The server runs in development mode with auto-reload enabled. Any changes to the code will automatically restart the server.
