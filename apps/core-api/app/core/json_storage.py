from sqlalchemy import JSON
from sqlalchemy.dialects.postgresql import JSONB

json_storage = JSON().with_variant(JSONB(), "postgresql")
