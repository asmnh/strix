import os


# Prevent LiteLLM from automatically reading dotenv files in production.
os.environ.setdefault("LITELLM_MODE", "PRODUCTION")
# Model capability lookups must not fetch a mutable catalog at import time.
os.environ["LITELLM_LOCAL_MODEL_COST_MAP"] = "True"
