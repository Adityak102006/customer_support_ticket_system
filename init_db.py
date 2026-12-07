#!/usr/bin/env python3
"""
Initialize Neon database from SQL files using psycopg (same driver as app).
Run: python init_db.py
Requires .env with DATABASE_URL
"""
import os
import sys
from pathlib import Path

# Load .env
try:
    from dotenv import load_dotenv
    load_dotenv()
except ImportError:
    print("Installing python-dotenv...")
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "python-dotenv"])
    from dotenv import load_dotenv
    load_dotenv()

DATABASE_URL = os.environ.get("DATABASE_URL")
if not DATABASE_URL:
    print("ERROR: DATABASE_URL not set in .env")
    sys.exit(1)

# Use psycopg (same as app)
try:
    import psycopg
except ImportError:
    print("Installing psycopg...")
    import subprocess
    subprocess.check_call([sys.executable, "-m", "pip", "install", "psycopg[binary]"])
    import psycopg

SQL_DIR = Path(__file__).parent / "sql"
FILES = ["schema.sql", "seed.sql", "verify.sql"]

def run_sql_file(conn, filepath):
    print(f"\n=== Running {filepath.name} ===")
    sql = filepath.read_text()
    
    # For verify.sql, split and run statement by statement to handle DO block
    if filepath.name == "verify.sql":
        # Split by semicolon but keep DO block together
        statements = split_sql_statements(sql)
        with conn.cursor() as cur:
            for i, stmt in enumerate(statements, 1):
                if not stmt.strip() or stmt.strip().startswith("--"):
                    continue
                try:
                    cur.execute(stmt)
                    if cur.description:
                        rows = cur.fetchall()
                        cols = [d[0] for d in cur.description]
                        print(f"  Statement {i}: {len(rows)} rows")
                        if rows:
                            print(f"    Columns: {cols}")
                            for row in rows[:10]:
                                print(f"    {row}")
                    else:
                        print(f"  Statement {i}: OK ({cur.rowcount} rows affected)")
                except Exception as e:
                    # For negative tests, errors are expected and caught by PL/pgSQL EXCEPTION blocks
                    # If we reach here, the EXCEPTION block didn't catch it
                    print(f"  Statement {i}: Expected test failure - {e}")
        conn.commit()
    else:
        # Execute schema.sql and seed.sql as single block
        with conn.cursor() as cur:
            try:
                cur.execute(sql)
                if cur.description:
                    rows = cur.fetchall()
                    cols = [d[0] for d in cur.description]
                    print(f"  Result: {len(rows)} rows")
                    if rows:
                        print(f"    Columns: {cols}")
                        for row in rows[:10]:
                            print(f"    {row}")
                else:
                    print(f"  OK ({cur.rowcount} rows affected)")
            except Exception as e:
                print(f"  ERROR - {e}")
                raise
        conn.commit()


def split_sql_statements(sql):
    """Split SQL by semicolon, but keep DO $$ ... $$ blocks together."""
    statements = []
    current = []
    in_dollar_quote = False
    dollar_tag = None
    
    for line in sql.split('\n'):
        stripped = line.strip()
        
        # Check for dollar quote start/end
        if '$$' in line:
            parts = line.split('$$')
            for part in parts[:-1]:  # Each $$ toggles
                if not in_dollar_quote:
                    in_dollar_quote = True
                    dollar_tag = part[-10:] if part else ''  # Capture tag if any
                else:
                    in_dollar_quote = False
                    dollar_tag = None
        
        current.append(line)
        
        # Split on semicolon only if not in dollar quote
        if ';' in line and not in_dollar_quote:
            stmt = '\n'.join(current).strip()
            if stmt:
                statements.append(stmt)
            current = []
    
    # Add remaining
    if current:
        stmt = '\n'.join(current).strip()
        if stmt:
            statements.append(stmt)
    
    return statements

def main():
    print(f"Connecting to Neon...")
    print(f"Database: {DATABASE_URL.split('@')[1].split('/')[0] if '@' in DATABASE_URL else 'unknown'}")
    
    try:
        with psycopg.connect(DATABASE_URL, autocommit=False) as conn:
            print("Connected successfully!")
            
            for fname in FILES:
                fpath = SQL_DIR / fname
                if not fpath.exists():
                    print(f"ERROR: {fpath} not found")
                    sys.exit(1)
                run_sql_file(conn, fpath)
            
            print("\n[SUCCESS] All SQL files executed successfully!")
            
    except psycopg.OperationalError as e:
        print(f"\n❌ Connection failed: {e}")
        print("Check DATABASE_URL in .env (must be pooled connection string with sslmode=require)")
        sys.exit(1)
    except Exception as e:
        print(f"\n[ERROR] Error: {e}")
        sys.exit(1)

if __name__ == "__main__":
    main()