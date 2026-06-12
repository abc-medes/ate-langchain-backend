import base64
import json
import logging
from typing import Any, Dict, Optional

from fastapi import Header, HTTPException
from supabase import Client, create_client

from ai_backend.config import SUPABASE_PRIVATE_KEY, SUPABASE_URL

logger = logging.getLogger(__name__)
role = json.loads(base64.urlsafe_b64decode(SUPABASE_PRIVATE_KEY.split('.')[1] + '=='))['role']
logger.debug("DEBUG service key role =", role)
# Initialize Supabase client
supabase: Client = create_client(SUPABASE_URL, SUPABASE_PRIVATE_KEY)
supabase.postgrest.auth(SUPABASE_PRIVATE_KEY)

class AuthService:
    @staticmethod
    async def verify_token(authorization: str = Header(...)) -> str:
        """
        Verify Supabase JWT token and return user_id.
        
        Args:
            authorization: The Authorization header containing the Bearer token
            
        Returns:
            str: The verified user ID
            
        Raises:
            HTTPException: If token is invalid or expired
        """
        try:
            token = authorization.replace('Bearer ', '')
            
            user = supabase.auth.get_user(token)

            if not user:
                raise HTTPException(
                    status_code=401,
                    detail="Invalid token"
                )
                
            return user.user.id
            
        except Exception as e:
            raise HTTPException(
                status_code=401,
                detail=f"Authentication failed: {str(e)}"
            ) from e

    @staticmethod
    async def get_user_profile(user_id: str) -> Dict[str, Any]:
        """
        Get user profile from Supabase.
        
        Args:
            user_id: The Supabase user ID
            
        Returns:
            Dict containing user profile data
            
        Raises:
            HTTPException: If user profile cannot be retrieved
        """
        try:
            response = supabase.table('profiles')\
                .select('*')\
                .eq('id', user_id)\
                .single()\
                .execute()
                
            if not response.data:
                raise HTTPException(
                    status_code=404,
                    detail="User profile not found"
                )
                
            return response.data
            
        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"Error retrieving user profile: {str(e)}"
            ) from e

    @staticmethod
    async def verify_user_access(user_id: str, required_role: Optional[str] = None) -> bool:
        """
        Verify if user has required access level.
        
        Args:
            user_id: The Supabase user ID
            required_role: Optional role requirement
            
        Returns:
            bool: True if user has access
            
        Raises:
            HTTPException: If user doesn't have required access
        """
        try:
            if not required_role:
                return True
                
            response = supabase.table('profiles')\
                .select('role')\
                .eq('id', user_id)\
                .single()\
                .execute()
                
            if not response.data or response.data.get('role') != required_role:
                raise HTTPException(
                    status_code=403,
                    detail="Insufficient permissions"
                )
                
            return True
            
        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"Error verifying user access: {str(e)}"
            ) from e

    @staticmethod
    async def refresh_token(refresh_token: str) -> Dict[str, str]:
        """
        Refresh the user's access token.
        
        Args:
            refresh_token: The refresh token
            
        Returns:
            Dict containing new access and refresh tokens
            
        Raises:
            HTTPException: If token refresh fails
        """
        try:
            response = supabase.auth.refresh_session(refresh_token)
            return {
                'access_token': response.session.access_token,
                'refresh_token': response.session.refresh_token
            }
            
        except Exception as e:
            raise HTTPException(
                status_code=401,
                detail=f"Token refresh failed: {str(e)}"
            ) from e

    @staticmethod
    async def delete_user(user_id: str) -> bool:
        """
        Permanently delete a Supabase Auth user (requires service role key).
        """
        try:
            supabase.auth.admin.delete_user(user_id)
            return True
        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"Failed to delete auth user: {str(e)}"
            ) from e

    @staticmethod
    async def sign_out(user_id: str) -> bool:
        """
        Sign out the user by invalidating their session.
        
        Args:
            user_id: The Supabase user ID
            
        Returns:
            bool: True if sign out successful
            
        Raises:
            HTTPException: If sign out fails
        """
        try:
            supabase.auth.sign_out()
            return True
            
        except Exception as e:
            raise HTTPException(
                status_code=500,
                detail=f"Sign out failed: {str(e)}"
            ) from e

    @staticmethod
    async def get_user_db_client(authorization: str = Header(...)) -> Client:
        """
        Verify token and return a user-specific Supabase client for RLS operations.
        """
        try:
            token = authorization.replace('Bearer ', '')
            user = supabase.auth.get_user(token)
            
            if not user:
                raise HTTPException(
                    status_code=401,
                    detail="Invalid token"
                )
            
            # Create user-specific client with their token
            user_db_client = create_client(SUPABASE_URL, token)
            return user_db_client
            
        except Exception as e:
            raise HTTPException(
                status_code=401,
                detail=f"Authentication failed: {str(e)}"
            ) from e