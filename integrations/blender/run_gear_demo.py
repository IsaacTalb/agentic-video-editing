"""Optional CPU check for the bundled editable Blender gear template."""
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True,help="New or empty folder for the gear scene and still")
    args=parser.parse_args()
    blender=shutil.which("blender")
    if not blender:
        parser.error("Blender 4.3 must be on PATH. Install it at blender.org; the studio does not install it automatically.")
    output=args.output.resolve()
    if output.exists() and (not output.is_dir() or any(output.iterdir())):
        parser.error("Choose a new or empty output folder. Existing files will not be overwritten.")
    script=Path(__file__).resolve().with_name("gear_scene.py")
    with tempfile.TemporaryDirectory(prefix="ave-blender-profile-") as profile:
        # Never use or modify the owner's Blender preferences or extension folders.
        env={key:value for key,value in os.environ.items() if not key.upper().startswith(("BLENDER_USER_", "BLENDER_SYSTEM_"))}
        env["BLENDER_USER_RESOURCES"]=profile
        result=subprocess.run([blender,"--version"],env=env,timeout=60,capture_output=True,text=True,check=True)
        if not result.stdout.startswith("Blender 4.3."):
            parser.error("This experiment is pinned to Blender 4.3.x; the primary studio doesn't require it.")
        output.mkdir(parents=True,exist_ok=True)
        subprocess.run([blender,"--background","--disable-autoexec","--factory-startup","--python-exit-code","12",
                        "--python",str(script),"--","--output",str(output)],env=env,check=True,timeout=250)
    for name in ("gear-study.blend","gear-preview.png","gear-study.json"):
        if not (output/name).is_file() or (output/name).stat().st_size==0:
            parser.error(f"Blender did not save {name}.")
    print(f"Saved scene and CPU still to {output}")


if __name__ == "__main__":
    main()
