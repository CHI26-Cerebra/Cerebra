# Constants for the LLMs
API_TYPE = "qw"
DB_API_TIMEOUT = 30  # seconds

# Paths
DB_ROOT = "./backend/Databases"
ST_MODEL_DIR = "./backend/RetrieveModel"

# Placeholder for prompts
PH_SQL = "SQL script"
PH_SCHEMAS = "Schemas"
PH_CONCEPTS = "Concepts"
PH_CANDIDATES = "Candidates"
PH_ANNOTATIONS = "Annotations"
PH_SUBQUERY = "Subquery"
PH_DOWNSTREAM_SUBQUERIES = "Downstream Subqueries"
PH_DELETED_ANNOTATIONS = "Deleted Annotations"

# Debug SQL snippets
LIMIT_NUM = 50 # Show only the first 50 items
DATA_TYPE_MAP = {
	"NULL": "categorical",
	"INTEGER": "numerical",
	"REAL": "numerical",
	"TEXT": "categorical",
	"BLOB": "unknown",
	"DATE": "categorical"
}

# RAG
TOP_N = 5

# Query name
MAIN_QUERY = "main query"