"""测试环境桩件：本仓库运行环境未安装 psycopg / pymysql / FastAPI，
仅用标准库即可验证领域算法与事务语义，因此把基础设施依赖替换成最小桩。"""
import sys
import types


def install():
    fastapi = types.ModuleType("fastapi")

    class HTTPException(Exception):
        def __init__(self, status_code, detail):
            super().__init__(detail)
            self.status_code = status_code
            self.detail = detail

    fastapi.HTTPException = HTTPException
    sys.modules.setdefault("fastapi", fastapi)

    psycopg = types.ModuleType("psycopg")
    psycopg.connect = lambda *args, **kwargs: None
    sys.modules.setdefault("psycopg", psycopg)
    psycopg_rows = types.ModuleType("psycopg.rows")
    psycopg_rows.dict_row = None
    sys.modules.setdefault("psycopg.rows", psycopg_rows)

    pymysql = types.ModuleType("pymysql")
    pymysql.connect = lambda *args, **kwargs: None
    sys.modules.setdefault("pymysql", pymysql)
    pymysql_cursors = types.ModuleType("pymysql.cursors")
    pymysql_cursors.DictCursor = object
    sys.modules.setdefault("pymysql.cursors", pymysql_cursors)
