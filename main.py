import pyodbc
from fastmcp import FastMCP
from fastapi import HTTPException
from dotenv import load_dotenv
import os
from datetime import datetime, date

load_dotenv()

SQL_SERVER = os.getenv("SQL_SERVER")
SQL_DATABASE = os.getenv("SQL_DATABASE")
SQL_USER = os.getenv("SQL_USER")
SQL_PASSWORD = os.getenv("SQL_PASSWORD")

def get_db_connection():
    conn_str = (
        "DRIVER={ODBC Driver 18 for SQL Server};"
        f"SERVER={SQL_SERVER};"
        f"DATABASE={SQL_DATABASE};"
        f"UID={SQL_USER};"
        f"PWD={SQL_PASSWORD};"
        "Encrypt=yes;"
        "TrustServerCertificate=yes;"
        "Connection Timeout=30;"
    )
    return pyodbc.connect(conn_str)

# Convert datetime to ISO 8601
def serialize_value(value):
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value

def serialize_row(columns, row):
    return {col: serialize_value(val) for col, val in zip(columns, row)}

mcp = FastMCP("roles-management-tool")

# ----------------------------------------
# LIST ROLES  (Corrected)
# ----------------------------------------
@mcp.tool()
async def list_roles(limit: int = 10):
    """Return top roles from the database. Example: list_roles(limit=2)"""
    conn = get_db_connection()
    cursor = conn.cursor()

    query = f"""
        SELECT TOP {limit}
            RoleID,
            RoleTitle,
            RoleDescription,
            RoleCountry,
            RoleMetroCity,
            RoleWorkLocation,
            RoleCreatedDate
        FROM dbo.Roles
        ORDER BY RoleID
    """

    cursor.execute(query)
    columns = [col[0] for col in cursor.description]
    results = [serialize_row(columns, row) for row in cursor.fetchall()]
    conn.close()

    return results

# ----------------------------------------
# Smart NLP Search (RoleTitle + Description + Skills)
# ----------------------------------------
@mcp.tool()
async def search_roles_on_keyword(query: str, limit: int = 5):
    """
    Smart search across RoleTitle, RoleDescription, RoleSkills, Project, Client.
    Lets user ask natural language questions like:
    - 'show me architect roles'
    - 'find sharepoint developer'
    - 'roles for microsoft'
    """

    conn = get_db_connection()
    cursor = conn.cursor()

    # Use parameterized LIKE search on multiple columns
    sql = f"""
        SELECT TOP ({limit})
            RoleID,
            RoleTitle,
            RoleDescription,
            RoleCountry,
            RoleMetroCity,
            RoleWorkLocation,
            RoleCreatedDate,
            ResourceStartDate,
            ResourceEndDate,
            Client,
            RoleSkills,
            Project,
            ProjectSupervisingEntityL1,
            RoleCareerLevelFrom,
            RoleCareerLevelTo
        FROM Roles
        WHERE 
            RoleTitle LIKE ?
            OR RoleDescription LIKE ?
            OR RoleSkills LIKE ?
            OR Project LIKE ?
            OR Client LIKE ?
            OR RoleCountry LIKE ?
            OR RoleMetroCity LIKE ?
        ORDER BY RoleID ASC
    """

    search_param = f"%{query}%"

    cursor.execute(sql, (
        search_param,
        search_param,
        search_param,
        search_param,
        search_param,
        search_param,
        search_param
    ))

    columns = [column[0] for column in cursor.description]
    results = [dict(zip(columns, row)) for row in cursor.fetchall()]

    conn.close()
    return results

# ----------------------------------------
# Smart NLP Search (Natural Language + Keyword Extraction)
# ----------------------------------------
import re

def extract_keywords(nl_query: str):
    """Extract meaningful keywords from natural language."""
    q = nl_query.lower()
    q = re.sub(r"[^a-zA-Z0-9\s\.]", " ", q)  # remove special chars

    stopwords = {
        "show", "me", "find", "give", "top", "roles", "role", "for",
        "search", "list", "any", "in", "with", "the"
    }

    words = [w for w in q.split() if w and w not in stopwords]

    return words if words else q.split()


@mcp.tool()
async def search_roles(query: str, limit: int = 5):
    """
    Natural language role search.
    Example:
    - show me architect roles
    - find sharepoint developer
    - roles for microsoft
    - .net roles
    """

    keywords = extract_keywords(query)

    # Build flexible multi-column dynamic query
    where_clauses = []
    params = []

    for k in keywords:
        clause = """
            (RoleTitle LIKE ? OR RoleDescription LIKE ? OR RoleSkills LIKE ?
             OR Client LIKE ? OR Project LIKE ?)
        """
        where_clauses.append(clause)

        like = f"%{k}%"
        params.extend([like, like, like, like, like])

    sql = f"""
        SELECT TOP ({limit})
            RoleID,
            RoleTitle,
            RoleDescription,
            RoleCountry,
            RoleMetroCity,
            RoleWorkLocation,
            RoleCreatedDate,
            ResourceStartDate,
            ResourceEndDate,
            Client,
            RoleSkills,
            Project,
            ProjectSupervisingEntityL1,
            RoleCareerLevelFrom,
            RoleCareerLevelTo
        FROM Roles
        WHERE {" AND ".join(where_clauses)}
        ORDER BY RoleID ASC
    """

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute(sql, params)

    columns = [column[0] for column in cursor.description]
    rows = cursor.fetchall()
    conn.close()

    return [dict(zip(columns, row)) for row in rows]
# ----------------------------------------
# HEALTH CHECK
# ----------------------------------------
@mcp.custom_route("/health", methods=["GET"])
def health_check(request):

    return {"status": "healthy", "service": "roles-management-tool"}

app = mcp.http_app()

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)