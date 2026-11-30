from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [("sp10_gallery_fixture", "0001_initial")]

    operations = [
        migrations.AddField(
            model_name="work",
            name="status",
            field=models.CharField(
                max_length=16,
                choices=(("visible", "공개"), ("hidden", "숨김")),
                default="visible",
            ),
        ),
    ]
