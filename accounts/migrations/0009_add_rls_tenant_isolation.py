from django.db import migrations
from core.rls import enable_tenant_rls, disable_tenant_rls


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0008_drop_active_user_has_university_constraint"),
    ]

    operations = [
        migrations.RunSQL(
            sql=enable_tenant_rls("accounts_user"),
            reverse_sql=disable_tenant_rls("accounts_user"),
        ),
        migrations.RunSQL(
            sql=enable_tenant_rls("accounts_email_token"),
            reverse_sql=disable_tenant_rls("accounts_email_token"),
        )
    ]