release: python manage.py migrate && python manage.py collectstatic --noinput
web: gunicorn lightcoral.wsgi --log-file -
worker: python manage.py qcluster