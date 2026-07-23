# Database migrations

The application creates the development schema on startup. Deployment environments should run the versioned migration in `versions/0001_initial.py` against the configured SQLAlchemy URL before starting the API.
