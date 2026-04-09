"""
OceanBase connector and operation wrapper.
Encapsulates all interactions with OceanBase cluster.
"""

import pymysql
import yaml
from typing import Optional, List, Dict, Tuple
from dataclasses import dataclass
import re


@dataclass
class QueryPlan:
    """SQL execution plan."""
    sql_id: str
    plan_hash: str
    operator: str
    cost: float
    rows: int


@dataclass
class SessionInfo:
    """Active session information."""
    session_id: int
    user: str
    host: str
    db: str
    command: str
    time: int
    state: str
    info: str


class OBConnector:
    """
    Connector for OceanBase operations.
    All OB interactions go through this class.
    """
    
    # Safe parameters that can be modified
    SAFE_PARAMETERS = {
        'parallel_servers_target',
        'ob_sql_work_area_percentage',
        'optimizer_index_cost_adj',
        'optimizer_dynamic_sampling',
        '_aggregation_optimization_settings',
        '_nlj_batching_enabled',
        'parallel_degree_policy',
        'cursor_sharing',
    }
    
    # Dangerous keywords to block
    DANGEROUS_KEYWORDS = [
        'drop', 'truncate', 'delete', 'update.*set.*=',
        'grant', 'revoke', 'create.*user', 'alter.*user',
        'shutdown', 'restart'
    ]
    
    def __init__(self, config_path: str = "config.yaml"):
        with open(config_path, 'r') as f:
            config = yaml.safe_load(f)
        self.config = config['oceanbase']
        self.conn = None
        self._connect()
    
    def _connect(self):
        """Establish connection to OceanBase."""
        self.conn = pymysql.connect(
            host=self.config['host'],
            port=self.config['port'],
            user=self.config['user'],
            password=self.config['password'],
            database=self.config['database'],
            autocommit=True,
            charset='utf8mb4'
        )
    
    def _is_safe_sql(self, sql: str) -> bool:
        """Check if SQL is safe to execute."""
        sql_lower = sql.lower()
        for keyword in self.DANGEROUS_KEYWORDS:
            if re.search(keyword, sql_lower):
                return False
        return True
    
    def execute(self, sql: str, params: tuple = None) -> Optional[List[Tuple]]:
        """
        Execute SQL safely.
        Returns results for SELECT, None for others.
        """
        if not self._is_safe_sql(sql):
            raise ValueError(f"SQL contains dangerous keywords: {sql[:100]}")
        
        try:
            with self.conn.cursor() as cur:
                cur.execute(sql, params)
                if sql.strip().lower().startswith('select'):
                    return cur.fetchall()
                return None
        except Exception as e:
            print(f"SQL execution failed: {e}")
            raise
    
    def set_parameter(self, name: str, value) -> bool:
        """
        Set a system parameter.
        Only allows safe parameters.
        """
        if name not in self.SAFE_PARAMETERS:
            raise ValueError(f"Parameter '{name}' is not in safe list")
        
        try:
            sql = f"ALTER SYSTEM SET {name} = '{value}'"
            self.execute(sql)
            print(f"  Set {name} = {value}")
            return True
        except Exception as e:
            print(f"  Failed to set {name}: {e}")
            return False
    
    def get_parameter(self, name: str) -> Optional[str]:
        """Get current parameter value."""
        try:
            result = self.execute(
                "SELECT value FROM oceanbase.__all_virtual_sys_parameter_stat WHERE name = %s",
                (name,)
            )
            if result:
                return result[0][0]
        except Exception as e:
            print(f"Failed to get parameter {name}: {e}")
        return None
    
    def create_outline(self, sql_text: str, outline_text: str, 
                       database: str = "test") -> bool:
        """
        Create an outline (execution plan hint).
        This is OceanBase's way to bind execution plans.
        """
        try:
            # First, normalize SQL (remove extra spaces, etc.)
            normalized_sql = ' '.join(sql_text.split())
            
            # Generate outline name
            import hashlib
            outline_name = f"HEALER_{hashlib.md5(normalized_sql.encode()).hexdigest()[:16]}"
            
            # Create outline
            sql = f"""
            CREATE OUTLINE {outline_name} ON '{normalized_sql}' 
            TO '{outline_text}'
            """
            self.execute(sql)
            print(f"  Created outline: {outline_name}")
            return True
        except Exception as e:
            print(f"  Failed to create outline: {e}")
            return False
    
    def drop_outline(self, outline_name: str) -> bool:
        """Drop an outline."""
        try:
            self.execute(f"DROP OUTLINE {outline_name}")
            return True
        except Exception as e:
            print(f"Failed to drop outline: {e}")
            return False
    
    def get_slow_queries(self, limit: int = 10) -> List[Dict]:
        """Get recent slow queries from gv$sql_audit."""
        try:
            result = self.execute(f"""
                SELECT sql_id, request_time, elapsed_time, 
                       execute_time, queue_time, 
                       left(sql_text, 200) as sql_text
                FROM oceanbase.gv$sql_audit
                WHERE elapsed_time > 1000000  -- > 1 second
                ORDER BY request_time DESC
                LIMIT {limit}
            """)
            
            queries = []
            for row in result:
                queries.append({
                    'sql_id': row[0],
                    'request_time': row[1],
                    'elapsed_time_us': row[2],
                    'execute_time_us': row[3],
                    'queue_time_us': row[4],
                    'sql_text': row[5]
                })
            return queries
        except Exception as e:
            print(f"Failed to get slow queries: {e}")
            return []
    
    def get_query_plan(self, sql_text: str) -> Optional[QueryPlan]:
        """Get execution plan for a SQL."""
        try:
            result = self.execute(f"EXPLAIN {sql_text}")
            if result:
                # Parse explain output
                plan_str = '\n'.join([str(r) for r in result])
                return QueryPlan(
                    sql_id="unknown",
                    plan_hash="unknown",
                    operator=plan_str[:100],
                    cost=0.0,
                    rows=0
                )
        except Exception as e:
            print(f"Failed to get query plan: {e}")
        return None
    
    def kill_session(self, session_id: int) -> bool:
        """Kill a specific session."""
        try:
            self.execute(f"KILL {session_id}")
            print(f"  Killed session {session_id}")
            return True
        except Exception as e:
            print(f"  Failed to kill session: {e}")
            return False
    
    def get_active_sessions(self) -> List[SessionInfo]:
        """Get list of active sessions."""
        try:
            result = self.execute("""
                SELECT ID, USER, HOST, DB, COMMAND, TIME, STATE, INFO
                FROM information_schema.PROCESSLIST
                WHERE COMMAND != 'Sleep'
            """)
            
            sessions = []
            for row in result:
                sessions.append(SessionInfo(
                    session_id=row[0],
                    user=row[1],
                    host=row[2],
                    db=row[3] or '',
                    command=row[4],
                    time=row[5] or 0,
                    state=row[6] or '',
                    info=row[7] or ''
                ))
            return sessions
        except Exception as e:
            print(f"Failed to get sessions: {e}")
            return []
    
    def flush_plan_cache(self) -> bool:
        """Flush the SQL plan cache."""
        try:
            self.execute("ALTER SYSTEM FLUSH PLAN CACHE GLOBAL")
            print("  Flushed plan cache")
            return True
        except Exception as e:
            print(f"  Failed to flush plan cache: {e}")
            return False
    
    def close(self):
        """Close connection."""
        if self.conn:
            self.conn.close()
    
    def __enter__(self):
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()


def main():
    """Test the connector."""
    print("Testing OceanBase connector...")
    
    with OBConnector() as ob:
        # Test parameter get/set
        print("\n[1] Testing parameters...")
        param = ob.get_parameter('parallel_servers_target')
        print(f"  Current parallel_servers_target: {param}")
        
        # Test slow queries
        print("\n[2] Testing slow query fetch...")
        slow = ob.get_slow_queries(limit=5)
        print(f"  Found {len(slow)} slow queries")
        
        # Test sessions
        print("\n[3] Testing session fetch...")
        sessions = ob.get_active_sessions()
        print(f"  Found {len(sessions)} active sessions")


if __name__ == "__main__":
    main()
