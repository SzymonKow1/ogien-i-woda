# Ogień i Woda (Fire & Water)

A two-player co-op platformer written in Python with PySide6 (Qt), with TCP multiplayer, custom 2D physics and a built-in level editor.

![Gameplay](docs/screenshot.png)

## Running

```bash
pip install PySide6
python server.py   # terminal 1
python main.py     # terminals 2 and 3, one per player
```

Pick a different character in each window and choose the same level. Both players currently have to be on the same computer.

## Controls

| Action     | WaterGirl | FireBoy |
|------------|:---------:|:-------:|
| Left/right | `A` / `D` | `J` / `L` |
| Jump       | `W`       | `I`     |

FireBoy dies in water, WaterGirl in lava, and acid kills both. To finish a level, both players must stand in their own doors at the same time.

## How it works

Clients and the server exchange newline-delimited JSON messages over TCP. Each client simulates its own character and receives the other player's position from the server. Levels are stored as JSON files in `maps/`.

*Educational project inspired by Fireboy and Watergirl, not affiliated with the original game.*