import pytest

from app.mcp_server.sql_guard import validate_client_sql


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM orders",
        "select name, sum(quantity * unit_price) from orders join customers on customers.id = customer_id group by name",
        "WITH t AS (SELECT 1 AS n) SELECT n FROM t",
        "SELECT * FROM generate_series(1, 500)",
        "SELECT * FROM information_schema.tables WHERE table_schema = 'public'",
        "SELECT * FROM orders;",
    ],
)
def test_allows_ordinary_selects(sql):
    assert validate_client_sql(sql)


@pytest.mark.parametrize(
    "sql",
    [
        "UPDATE orders SET status = 'x'",
        "SELECT 1; SELECT 2",
        "",
        # superuser-only server functions reachable from a bare SELECT
        "SELECT pg_read_file('/etc/passwd')",
        "SELECT * FROM pg_ls_dir('/')",
        "SELECT lo_export(1, '/tmp/x')",
        "SELECT PG_SLEEP(5)",
        "SELECT * FROM dblink('host=x', 'select 1') AS t(a int)",
        "SELECT set_config('search_path', 'app', false)",
        # arbitrary SQL smuggled through a string argument
        "SELECT query_to_xml('select 1', false, false, '')",
        # internal schema (chat history, document metadata)
        "SELECT * FROM app.conversation_turns",
        'SELECT * FROM "app"."documents"',
        "SELECT * FROM public.orders o, APP . documents d",
    ],
)
def test_rejects_unsafe_queries(sql):
    with pytest.raises(ValueError):
        validate_client_sql(sql)


def test_column_names_containing_app_are_not_confused_with_the_schema():
    assert validate_client_sql("SELECT happ.id FROM orders happ")
    assert validate_client_sql("SELECT order_date FROM orders WHERE status = 'approved'")
