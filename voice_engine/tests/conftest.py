"""Pytest configuration for voice_engine tests."""
import os

os.environ.setdefault("NEXUS_IGNORE_DOTENV", "1")
os.environ.setdefault("SUPABASE_URL", "http://127.0.0.1:54321")
os.environ.setdefault("SUPABASE_PUBLISHABLE_KEY", "test-publishable-key")
os.environ.setdefault("SUPABASE_SERVICE_ROLE_KEY", "test-service-role-key")
