"""Use candidate templates with separate source, consumer and output paths."""

from pathlib import Path
import shutil


def copy_workflow_source(source):
    shutil.copytree(Path(__file__).resolve().parents[1] / 'workflows', source / 'deploy/workflows')
    return source
