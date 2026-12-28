from threats_watcher.core import main_watch
from threats_watcher.models import Source, PostUrl, TrendyWord
from django.db.models import Count
main_watch()
for status in Source.objects.values("last_status_code").annotate(total=Count("pk")):
 print(status)
print("Posts",PostUrl.objects.count(),"Trends",TrendyWord.objects.count())
