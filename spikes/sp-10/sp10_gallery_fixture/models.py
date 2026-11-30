"""제품 구현 전 Django migration 동작을 실증하기 위한 합성 작품 모델."""

from django.db import models


class Work(models.Model):
    url_key = models.URLField(max_length=2048, unique=True)
    title = models.CharField(max_length=100)
    status = models.CharField(
        max_length=16,
        choices=(("visible", "공개"), ("hidden", "숨김")),
        default="visible",
    )

    class Meta:
        db_table = "sp10_fixture_work"
