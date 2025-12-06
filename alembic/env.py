from __future__ import with_statement
import sys
from os.path import dirname, abspath
from logging.config import fileConfig

from sqlalchemy import engine_from_config, pool
from sqlalchemy import MetaData
from alembic import context

# Importez vos modèles SQLAlchemy
from backend.models import Base  # Assurez-vous d'importer la base et les modèles depuis votre fichier models.py

# Lire la configuration du fichier .ini pour connecter à la base de données
config = context.config

# Interagir avec l'instance 'MetaData' de vos modèles SQLAlchemy
target_metadata = Base.metadata  # C'est ici que vous définissez vos modèles SQLAlchemy

# Autres configurations (connexion à la base, etc.)...
fileConfig(config.config_file_name)
