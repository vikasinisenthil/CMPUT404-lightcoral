[![Review Assignment Due Date](https://classroom.github.com/assets/deadline-readme-button-22041afd0340ce965d47ae6ef1cefeee28c7c493a6346c4f15d667ab976d596c.svg)](https://classroom.github.com/a/etkNZkSE)
CMPUT404-project-socialdistribution
===================================

CMPUT404-project-socialdistribution

See [the web page](https://uofa-cmput404.github.io/general/project.html) for a description of the project.

## Steps to Run

If you have the repository already:

### Setup
- `git checkout production`
- In the directory: `python3 -m venv venv`
- `source venv/bin/activate`
- `pip install -r requirements.txt`
- `python manage.py collectstatic`
- `python manage.py runserver`
- `python manage.py createsuperuser` to make a superuser

### For creating two nodes/databases to test node-to-node locally
- `python manage.py createsuperuser`
- `python manage.py runserver 8000`  # runs on the default port (likely 8000)
- Open a new terminal: `export PORT="8001"`
- `python manage.py createsuperuser`
- `python manage.py runserver 8001`


Make a distributed social network!

## License

This project is licensed under the MIT License – see the [LICENSE](LICENSE) file for details.

## Copyright

The authors claiming copyright, if they wish to be known, can list their names here...

Team Member Names
* Hamidat Bello
* Smriti Hari
* Tomiwa Orimoloye
* Angela Dakay
* Arsalan Firoozkoohi
* Vikasini Senthilkumar

