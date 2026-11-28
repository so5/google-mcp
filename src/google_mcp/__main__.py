import argparse
import sys

from .auth import Services
from .config import ConfigError, config_dir, load_config, load_profile
from .server import App, build_server
from .workspace import Workspace


def main(argv=None) -> None:
    p = argparse.ArgumentParser(prog="google-mcp", description="Google Drive/Docs/Sheets/Slides MCP server (stdio)")
    p.add_argument("--profile", required=True, help="profile name (<config dir>/profiles/NAME.json)")
    p.add_argument("--workspace", required=True, help="absolute path of the directory local files may be "
                   "read from / written to")
    args = p.parse_args(argv)
    try:
        cdir = config_dir()
        profile = load_profile(cdir, args.profile)
        config = load_config(cdir)
        workspace = Workspace(args.workspace)
    except (ConfigError, ValueError) as e:
        sys.exit(f"error: {e}")
    app = App(Services(profile, cdir), config, workspace, cdir, profile.name)
    build_server(app).run("stdio")


if __name__ == "__main__":
    main()
