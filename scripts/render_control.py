"""Render only the trusted, locally authored Alembic template into temporary storage."""

import io
import shutil
import tempfile
from pathlib import Path

from alembic import command
from alembic.config import Config

from apps.api.proof import MIGRATION, REVISION, ROOT


def render():
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        versions = directory / "versions"
        versions.mkdir()
        shutil.copy(ROOT / Path(MIGRATION).parents[1] / "env.py", directory)
        (versions / Path(MIGRATION).name).write_text(REVISION)
        output = io.StringIO()
        config = Config(output_buffer=output)
        config.set_main_option("script_location", str(directory))
        command.upgrade(config, "head", sql=True)
        apply = output.getvalue()
        output.seek(0)
        output.truncate()
        command.downgrade(config, "head:base", sql=True)
        return {"apply": apply, "revert": output.getvalue()}


if __name__ == "__main__":
    import json

    print(json.dumps(render()))
