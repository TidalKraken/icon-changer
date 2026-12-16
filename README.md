<img src="icon.png" width="96" alt="Icon Changer">

# Icon Changer

Change individual application icons on Zorin OS. Search your launchers, preview an icon from your current theme or open a PNG, then click **Apply icon**. Select **Restore original** to undo the change.

## Install on Zorin OS

Download [Icon Changer 1.3.0](https://github.com/TidalKraken/icon-changer/releases/download/v1.3.0/icon-changer_1.3.0_all.deb) and open it in Software. Launch **Icon Changer** from the applications menu.

## Build from source

From the repository directory on Zorin OS 18, run

```sh
sudo apt install dpkg libgdk-pixbuf2.0-bin
sh build.sh
sudo apt install ./icon-changer_1.3.0_all.deb
```

To run directly with Python 3, PyGObject GTK 3, librsvg and PyGObject Cairo bindings installed, use `/usr/bin/python3 icon_changer.py`.

## How changes work

Icon Changer writes per-user desktop entries under `~/.local/share/applications` and stores imported icons in `~/.local/share/icon-studio` by default. System launchers stay untouched. Some pinned icons may refresh only after you sign out and back in.

Custom launchers can mask later changes to the original application launcher. Restore the original to pick up those changes. If you want to undo customizations before uninstalling, restore each changed launcher first.

SVG files up to 16 MiB are rendered as 512 × 512 transparent PNGs. Use self-contained SVGs with embedded artwork. Changes to the source file require another import.
