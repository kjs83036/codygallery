from django.db import migrations, models


class Migration(migrations.Migration):
    initial = True

    dependencies = []

    operations = [
        migrations.CreateModel(
            name="Work",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("url_key", models.URLField(max_length=2048, unique=True)),
                ("title", models.CharField(max_length=100)),
            ],
            options={"db_table": "sp10_fixture_work"},
        ),
    ]
