def enable_tenant_rls(table):
    return f"""
    ALTER TABLE {table} ENABLE ROW LEVEL SECURITY;
    ALTER TABLE {table} FORCE ROW LEVEL SECURITY;
    
    CREATE POLICY tenant_isolation ON {table}
        AS PERMISSIVE
        FOR ALL
        TO campus_app
        USING (
            university_id = NULLIF(current_setting('app.university_id', true), '')::uuid
        )
        WITH CHECK (
            university_id = NULLIF(current_setting('app.university_id', true), '')::uuid
        );
    """

def disable_tenant_rls(table):
    return f"""
    DROP POLICY IF EXISTS tenant_isolation ON {table};
    ALTER TABLE {table} NO FORCE ROW LEVEL SECURITY;
    ALTER TABLE {table} DISABLE ROW LEVEL SECURITY;
    """