from PySide6.QtWidgets import (QApplication, QGraphicsView, QGraphicsRectItem, QGraphicsItem,
                               QGraphicsScene, QWidget, QVBoxLayout, QPushButton, QStackedWidget,
                               QLabel, QHBoxLayout, QSpinBox, QMessageBox, QFileDialog, QScrollArea,
                               QGraphicsTextItem, QLineEdit, QComboBox)
from PySide6.QtGui import QPainter, QColor, QPen, QFont
from PySide6.QtCore import Qt, QTimer, Signal, QObject, QRect, QThread
import json
import os
import socket

LOGICAL_WIDTH = 1200
LOGICAL_HEIGHT = 900
TILE_SIZE = int(1200 / 40)
COLS = 40
ROWS = 30


class NetworkWorker(QThread):
    data_received = Signal(list)
    box_received = Signal(dict)

    def __init__(self, host='127.0.0.1', port=65432):
        super().__init__()
        self.host = host
        self.port = port
        self.client_socket = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.running = False

    def run(self):
        try:
            self.client_socket.connect((self.host, self.port))
            self.running = True
            buffer = ""
            while self.running:
                data = self.client_socket.recv(4096)
                if not data:
                    break
                buffer += data.decode('utf-8')
                while '\n' in buffer:
                    line, buffer = buffer.split('\n', 1)
                    if line.strip():
                        msg = json.loads(line)
                        if msg.get("action") == "UPDATE_ALL":
                            self.data_received.emit(msg.get("players"))
                        elif msg.get("action") == "UPDATE_BOX":
                            self.box_received.emit(msg)
        except Exception as e:
            print("Błąd połączenia z serwerem:", e)

    def send_position(self, x, y, p_type, nick):
        if self.running:
            msg = {"action": "POSITION", "x": x, "y": y, "type": p_type, "nick": nick}
            try:
                self.client_socket.sendall((json.dumps(msg) + '\n').encode('utf-8'))
            except:
                print("Błąd wysyłania danych do serwera")
                pass

    def send_box_position(self, box_id, x, y):
        if self.running:
            msg = {"action": "BOX_POSITION", "id": box_id, "x": x, "y": y}
            try:
                self.client_socket.sendall((json.dumps(msg) + '\n').encode('utf-8'))
            except:
                pass

    def stop(self):
        self.running = False
        try:
            self.client_socket.close()
        except:
            pass


class EventBus(QObject):
    trigger_activated = Signal(int)
    trigger_deactivated = Signal(int)
    group_state_changed = Signal(int, bool)
    fire_checkpoint = Signal(float, float)
    water_checkpoint = Signal(float, float)
    fire_in_door = Signal(bool)
    water_in_door = Signal(bool)


class GameObject(QGraphicsRectItem):
    def __init__(self):
        super().__init__()
        self.setFlag(QGraphicsItem.ItemIsFocusable)

    def tick(self, keys_pressed): pass


class StaticBody(GameObject):
    def __init__(self): super().__init__()


class Ground(StaticBody):
    def __init__(self, x, y):
        super().__init__()
        self.setRect(-0.5, -0.5, TILE_SIZE + 1.0, TILE_SIZE + 1.0)
        self.setBrush(QColor("#454545"))
        self.setPen(Qt.NoPen)
        self.setPos(x, y)


class InvisibleFloor(QGraphicsRectItem):
    def __init__(self, x, y):
        super().__init__(0, 0, TILE_SIZE, 10)
        self.setBrush(Qt.transparent)
        self.setPen(Qt.NoPen)
        self.setPos(x, y)


class Liquid(GameObject):
    def __init__(self, x, y):
        super().__init__()
        self.setRect(-0.5, -0.5, TILE_SIZE + 1.0, TILE_SIZE + 1.0)
        self.setPen(Qt.NoPen)
        self.setPos(x, y)
        self.floor = InvisibleFloor(self.x(), self.y() + TILE_SIZE - 5)


class WaterPool(Liquid):
    def __init__(self, x, y):
        super().__init__(x, y)
        self.setBrush(QColor("#2196F3"))


class LavaPool(Liquid):
    def __init__(self, x, y):
        super().__init__(x, y)
        self.setBrush(QColor("#F44336"))


class AcidPool(Liquid):
    def __init__(self, x, y):
        super().__init__(x, y)
        self.setBrush(QColor("#4CAF50"))


class Door(GameObject):
    def __init__(self, x, y, player_class, event_bus):
        super().__init__()
        self.setRect(0, -TILE_SIZE, TILE_SIZE, TILE_SIZE * 2)
        self.event_bus = event_bus
        self.player_class = player_class
        self.was_colliding = False
        self.setBrush(Qt.transparent)
        pen = QPen(QColor("#F44336") if self.player_class == FireBoy else QColor("#00BCD4"))
        pen.setWidth(4)
        self.setPen(pen)
        self.inner = QGraphicsRectItem(4, -TILE_SIZE + 4, TILE_SIZE - 8, (TILE_SIZE * 2) - 8, self)
        self.inner.setBrush(QColor(20, 20, 20, 200))
        self.inner.setPen(Qt.NoPen)
        self.txt = QGraphicsTextItem("D", self)
        self.txt.setDefaultTextColor(Qt.white)
        self.txt.setFont(QFont("Arial", 14, QFont.Bold))
        self.txt.setPos(TILE_SIZE * 0.1, -TILE_SIZE * 0.2)
        self.setPos(x, y)

    def tick(self, keys_pressed):
        is_colliding = False
        for item in self.collidingItems(Qt.IntersectsItemBoundingRect):
            if isinstance(item, self.player_class):
                is_colliding = True
                break
        if is_colliding != self.was_colliding:
            self.was_colliding = is_colliding
            if self.player_class == FireBoy:
                self.event_bus.fire_in_door.emit(is_colliding)
            else:
                self.event_bus.water_in_door.emit(is_colliding)


class Button(GameObject):
    def __init__(self, x, y, group_id, event_bus):
        super().__init__()
        self.group_id = group_id
        self.event_bus = event_bus
        self.was_pressed = False
        self.setRect(0, 0, TILE_SIZE, TILE_SIZE * 0.4)
        self.setPos(x, y + TILE_SIZE * 0.6)
        self.setBrush(QColor("#E91E63"))
        self.setPen(Qt.NoPen)

    def tick(self, keys_pressed):
        is_pressed = False
        for item in self.collidingItems(Qt.IntersectsItemBoundingRect):
            if isinstance(item, RigidBody): is_pressed = True
        if is_pressed and not self.was_pressed:
            self.event_bus.trigger_activated.emit(self.group_id)
        elif not is_pressed and self.was_pressed:
            self.event_bus.trigger_deactivated.emit(self.group_id)
        self.was_pressed = is_pressed


class Lever(GameObject):
    def __init__(self, x, y, group_id, event_bus):
        super().__init__()
        self.group_id = group_id
        self.event_bus = event_bus
        self.is_on = False
        self.was_colliding = False
        self.setRect(0, 0, TILE_SIZE * 0.25, TILE_SIZE)
        self.setPos(x + (TILE_SIZE * 0.375), y)
        self.setBrush(QColor("#880E4F"))
        self.setPen(Qt.NoPen)

    def tick(self, keys_pressed):
        is_colliding_now = False
        for item in self.collidingItems(Qt.IntersectsItemBoundingRect):
            if isinstance(item, RigidBody): is_colliding_now = True; break
        if is_colliding_now and not self.was_colliding:
            self.is_on = not self.is_on
            self.setBrush(QColor("#FFEB3B") if self.is_on else QColor("#880E4F"))
            if self.is_on:
                self.event_bus.trigger_activated.emit(self.group_id)
            else:
                self.event_bus.trigger_deactivated.emit(self.group_id)
        self.was_colliding = is_colliding_now


class Elevator(StaticBody):
    def __init__(self, x, y, group_id, rise_tiles, event_bus):
        super().__init__()
        self.group_id = group_id
        self.is_active = False
        self.setRect(0, 0, TILE_SIZE, TILE_SIZE // 2)
        self.setPos(x, y)
        self.setBrush(QColor(Qt.darkMagenta))
        self.setPen(Qt.NoPen)
        self.start_y = y
        self.target_y = y - (TILE_SIZE * rise_tiles)
        self.speed = 2
        event_bus.group_state_changed.connect(self.on_group_state_changed)

    def on_group_state_changed(self, group_id, is_active):
        if self.group_id == group_id: self.is_active = is_active

    def tick(self, keys_pressed):
        if self.is_active and self.y() > self.target_y:
            self.moveBy(0, -self.speed)
        elif not self.is_active and self.y() < self.start_y:
            self.moveBy(0, self.speed)


class RigidBody(GameObject):
    def __init__(self):
        super().__init__()
        self.velocity_x = 0
        self.velocity_y = 0
        self.gravity = 0.4
        self.is_grounded = False

    def set_gravity(self, value):
        self.gravity = value

    def check_death(self):
        my_rect = self.sceneBoundingRect()
        for item in self.collidingItems(Qt.IntersectsItemBoundingRect):
            if isinstance(item, (AcidPool, WaterPool, LavaPool)):
                item_rect = item.sceneBoundingRect()
                if my_rect.top() >= item_rect.bottom() - 5: continue
                if isinstance(item, AcidPool): return True
                if isinstance(item, WaterPool) and isinstance(self, FireBoy): return True
                if isinstance(item, LavaPool) and isinstance(self, WaterGirl): return True
        return False

    def tick(self, keys_pressed):
        self.velocity_y += self.gravity
        self.moveBy(0, self.velocity_y)
        self.is_grounded = False

        my_rect = self.sceneBoundingRect()
        for item in self.collidingItems(Qt.IntersectsItemBoundingRect):
            if item == self or (isinstance(item, Player) and isinstance(self, Player)): continue
            if isinstance(item, (StaticBody, InvisibleFloor, PushableBox)):
                item_rect = item.sceneBoundingRect()
                if my_rect.right() <= item_rect.left() + 2 or my_rect.left() >= item_rect.right() - 2: continue
                if self.velocity_y > 0:
                    self.moveBy(0, item_rect.top() - my_rect.bottom())
                    self.velocity_y = 0
                    self.is_grounded = True
                    my_rect = self.sceneBoundingRect()
                elif self.velocity_y < 0:
                    self.moveBy(0, item_rect.bottom() - my_rect.top())
                    self.velocity_y = 0
                    my_rect = self.sceneBoundingRect()

        if self.velocity_x != 0:
            self.moveBy(self.velocity_x, 0)
            my_rect = self.sceneBoundingRect()
            for item in self.collidingItems(Qt.IntersectsItemBoundingRect):
                if item == self or (isinstance(item, Player) and isinstance(self, Player)): continue

                if isinstance(self, Player) and isinstance(item, PushableBox):
                    item_rect = item.sceneBoundingRect()
                    if my_rect.bottom() <= item_rect.top() + 2 or my_rect.top() >= item_rect.bottom() - 2: continue

                    push_dist = 0
                    if self.velocity_x > 0:
                        push_dist = my_rect.right() - item_rect.left()
                    elif self.velocity_x < 0:
                        push_dist = my_rect.left() - item_rect.right()

                    if push_dist != 0:
                        item.moveBy(push_dist, 0)
                        box_rect = item.sceneBoundingRect()
                        for sub in item.collidingItems(Qt.IntersectsItemBoundingRect):
                            if sub == item or sub == self or isinstance(sub, Player): continue
                            if isinstance(sub, (StaticBody, InvisibleFloor, PushableBox)):
                                sub_rect = sub.sceneBoundingRect()
                                if box_rect.bottom() <= sub_rect.top() + 2 or box_rect.top() >= sub_rect.bottom() - 2: continue
                                if push_dist > 0:
                                    item.moveBy(sub_rect.left() - box_rect.right(), 0)
                                elif push_dist < 0:
                                    item.moveBy(sub_rect.right() - box_rect.left(), 0)
                                break

                        if getattr(self, 'is_local', False):
                            scene = self.scene()
                            if hasattr(scene, 'network'):
                                scene.network.send_box_position(item.box_id, item.x(), item.y())

                        item_rect = item.sceneBoundingRect()
                        if self.velocity_x > 0:
                            self.moveBy(item_rect.left() - my_rect.right(), 0)
                        elif self.velocity_x < 0:
                            self.moveBy(item_rect.right() - my_rect.left(), 0)
                        my_rect = self.sceneBoundingRect()

                elif isinstance(item, (StaticBody, InvisibleFloor, PushableBox)):
                    item_rect = item.sceneBoundingRect()
                    if my_rect.bottom() <= item_rect.top() + 2 or my_rect.top() >= item_rect.bottom() - 2: continue
                    if self.velocity_x > 0:
                        self.moveBy(item_rect.left() - my_rect.right(), 0)
                        my_rect = self.sceneBoundingRect()
                    elif self.velocity_x < 0:
                        self.moveBy(item_rect.right() - my_rect.left(), 0)
                        my_rect = self.sceneBoundingRect()


class PushableBox(RigidBody):
    def __init__(self, x, y, box_id="box"):
        super().__init__()
        self.box_id = box_id
        self.setRect(0, 0, TILE_SIZE, TILE_SIZE)
        self.setBrush(QColor("#FFA000"))
        self.setPen(Qt.NoPen)
        self.setPos(x, y)

    def check_death(self): return False


class Player(RigidBody):
    def __init__(self):
        super().__init__()
        self.setFlag(QGraphicsItem.ItemIsFocusable)
        self.move_left_key = self.move_right_key = self.jump_key = None
        self.speed = 4
        self.jump_strength = 9.9
        self.is_local = True
        self.nick_text = QGraphicsTextItem("", self)
        self.nick_text.setDefaultTextColor(Qt.white)
        self.nick_text.setFont(QFont("Arial", 10, QFont.Bold))
        self.nick_text.setPos(-10, -20)

    def set_nick(self, nick):
        self.nick_text.setPlainText(nick)

    def set_speed(self, value):
        self.speed = value

    def set_jump_strength(self, value):
        self.jump_strength = value

    def tick(self, keys_pressed):
        if not self.is_local: return
        self.velocity_x = 0
        if self.move_left_key in keys_pressed: self.velocity_x = -self.speed
        if self.move_right_key in keys_pressed: self.velocity_x = self.speed
        if self.jump_key in keys_pressed and self.is_grounded: self.velocity_y = -self.jump_strength
        super().tick(keys_pressed)


class WaterGirl(Player):
    def __init__(self, width, height):
        super().__init__()
        self.setRect(0, 0, width * 0.8, height)
        self.setBrush(QColor("#00BCD4"))
        self.setPen(Qt.NoPen)
        self.move_left_key = Qt.Key_A
        self.move_right_key = Qt.Key_D
        self.jump_key = Qt.Key_W


class FireBoy(Player):
    def __init__(self, width, height):
        super().__init__()
        self.setRect(0, 0, width * 0.8, height)
        self.setBrush(QColor("#F44336"))
        self.setPen(Qt.NoPen)
        self.move_left_key = Qt.Key_J
        self.move_right_key = Qt.Key_L
        self.jump_key = Qt.Key_I


class Checkpoint(GameObject):
    def __init__(self, x, y, event_bus):
        super().__init__()
        self.event_bus = event_bus
        self.setRect(0, 0, TILE_SIZE, TILE_SIZE)
        self.setPos(x, y)
        self.setBrush(Qt.transparent)
        self.setPen(Qt.NoPen)
        self.txt = QGraphicsTextItem("C", self)
        self.txt.setDefaultTextColor(Qt.white)
        self.txt.setFont(QFont("Arial", 16, QFont.Bold))
        self.txt.setPos(TILE_SIZE * 0.2, TILE_SIZE * 0.1)
        self.fire_activated = self.water_activated = False

    def tick(self, keys_pressed):
        if not self.fire_activated or not self.water_activated:
            for item in self.collidingItems(Qt.IntersectsItemBoundingRect):
                if isinstance(item, FireBoy) and not self.fire_activated:
                    self.fire_activated = True
                    self.event_bus.fire_checkpoint.emit(self.x(), self.y())
                elif isinstance(item, WaterGirl) and not self.water_activated:
                    self.water_activated = True
                    self.event_bus.water_checkpoint.emit(self.x(), self.y())
        if self.fire_activated and self.water_activated:
            self.txt.setDefaultTextColor(QColor("#4CAF50"))
        elif self.fire_activated:
            self.txt.setDefaultTextColor(QColor("#F44336"))
        elif self.water_activated:
            self.txt.setDefaultTextColor(QColor("#00BCD4"))


class GameScene(QGraphicsScene):
    level_completed = Signal()

    def __init__(self, map_file_name, my_nick, my_type, parent=None):
        super().__init__(parent)
        self.setSceneRect(0, 0, LOGICAL_WIDTH, LOGICAL_HEIGHT)
        self.map_file_name = map_file_name
        self.config = {}
        self.event_bus = EventBus()
        self.active_groups_count = {}
        self.my_nick = my_nick
        self.my_type = my_type

        self.boxes = {}

        self.event_bus.trigger_activated.connect(self.on_trigger_activated)
        self.event_bus.trigger_deactivated.connect(self.on_trigger_deactivated)
        self.event_bus.fire_checkpoint.connect(self.update_fire_spawn)
        self.event_bus.water_checkpoint.connect(self.update_water_spawn)
        self.event_bus.fire_in_door.connect(self.on_fire_door)
        self.event_bus.water_in_door.connect(self.on_water_door)

        self.fire_at_door = self.water_at_door = False
        self.fire = self.water = None
        self.spawn_fire = self.spawn_water = (0, 0)

        self.load_map()
        self.load_config()

        self.timer = QTimer()
        self.keyPressed = set()
        self.timer.timeout.connect(self.game_tick)
        self.timer.setInterval(16.67)
        self.timer.start()

        self.network = NetworkWorker()
        self.network.data_received.connect(self.update_network_players)
        self.network.box_received.connect(self.update_network_box)
        self.network.start()

    def update_network_players(self, players_data):
        for p in players_data:
            if p["type"] != self.my_type:
                if p["type"] == "FireBoy" and self.fire:
                    self.fire.setPos(p["x"], p["y"])
                    self.fire.set_nick(p.get("nick", "Gracz"))
                elif p["type"] == "WaterGirl" and self.water:
                    self.water.setPos(p["x"], p["y"])
                    self.water.set_nick(p.get("nick", "Gracz"))

    def update_network_box(self, box_data):
        box_id = box_data.get("id")
        if box_id in self.boxes:
            self.boxes[box_id].setPos(box_data["x"], box_data["y"])
            self.boxes[box_id].velocity_x = 0
            self.boxes[box_id].velocity_y = 0

    def stop_network(self):
        self.network.stop()
        self.network.wait()

    def on_trigger_activated(self, group_id):
        self.active_groups_count[group_id] = self.active_groups_count.get(group_id, 0) + 1
        if self.active_groups_count[group_id] == 1: self.event_bus.group_state_changed.emit(group_id, True)

    def on_trigger_deactivated(self, group_id):
        self.active_groups_count[group_id] = max(0, self.active_groups_count.get(group_id, 0) - 1)
        if self.active_groups_count[group_id] == 0: self.event_bus.group_state_changed.emit(group_id, False)

    def update_fire_spawn(self, x, y):
        self.spawn_fire = (x, y)

    def update_water_spawn(self, x, y):
        self.spawn_water = (x, y)

    def on_fire_door(self, is_in):
        self.fire_at_door = is_in; self.check_win_condition()

    def on_water_door(self, is_in):
        self.water_at_door = is_in; self.check_win_condition()

    def check_win_condition(self):
        if self.fire_at_door and self.water_at_door:
            self.timer.stop()
            self.level_completed.emit()

    def load_config(self):
        try:
            with open("config.json", "r") as config_file:
                config_data = json.load(config_file)
                for key, value in config_data.items():
                    if isinstance(value, (int, float)): self.config[key] = value
        except FileNotFoundError:
            pass
        if self.fire:
            if "player_speed" in self.config: self.fire.set_speed(self.config["player_speed"])
            if "jump_strength" in self.config: self.fire.set_jump_strength(self.config["jump_strength"])
            if "gravity" in self.config: self.fire.set_gravity(self.config["gravity"])
        if self.water:
            if "player_speed" in self.config: self.water.set_speed(self.config["player_speed"])
            if "jump_strength" in self.config: self.water.set_jump_strength(self.config["jump_strength"])
            if "gravity" in self.config: self.water.set_gravity(self.config["gravity"])

    def load_map(self):
        self.boxes.clear()
        try:
            with open(self.map_file_name, "r") as map_file:
                map_data = json.load(map_file)

            for row_index, line in enumerate(map_data.get("grid", [])):
                for col_index, char in enumerate(line):
                    x = col_index * TILE_SIZE;
                    y = row_index * TILE_SIZE
                    if char == 'X':
                        self.addItem(Ground(x, y))
                    elif char == 'A':
                        acid = AcidPool(x, y); self.addItem(acid); self.addItem(acid.floor)
                    elif char == 'L':
                        lava = LavaPool(x, y); self.addItem(lava); self.addItem(lava.floor)
                    elif char == 'P':
                        water = WaterPool(x, y); self.addItem(water); self.addItem(water.floor)

            for entity in map_data.get("entities", []):
                x = entity["x"] * TILE_SIZE;
                y = entity["y"] * TILE_SIZE
                obj_type = entity.get("type")

                if obj_type == "FireBoy":
                    self.fire = FireBoy(TILE_SIZE, TILE_SIZE * 1.3)
                    self.fire.setPos(x, y)
                    self.fire.is_local = (self.my_type == "FireBoy")
                    if self.fire.is_local: self.fire.set_nick(self.my_nick)
                    self.spawn_fire = (x, y)
                    self.addItem(self.fire)
                elif obj_type == "WaterGirl":
                    self.water = WaterGirl(TILE_SIZE, TILE_SIZE * 1.3)
                    self.water.setPos(x, y)
                    self.water.is_local = (self.my_type == "WaterGirl")
                    if self.water.is_local: self.water.set_nick(self.my_nick)
                    self.spawn_water = (x, y)
                    self.addItem(self.water)
                elif obj_type == "FireDoor":
                    self.addItem(Door(x, y, FireBoy, self.event_bus))
                elif obj_type == "WaterDoor":
                    self.addItem(Door(x, y, WaterGirl, self.event_bus))
                elif obj_type == "Button":
                    self.addItem(Button(x, y, entity.get("group_id", 0), self.event_bus))
                elif obj_type == "Lever":
                    self.addItem(Lever(x, y, entity.get("group_id", 0), self.event_bus))
                elif obj_type == "Elevator":
                    self.addItem(Elevator(x, y, entity.get("group_id", 0), entity.get("rise_tiles", 1), self.event_bus))
                elif obj_type == "PushableBox":
                    box_id = f"box_{x}_{y}"
                    box = PushableBox(x, y, box_id)
                    self.boxes[box_id] = box
                    self.addItem(box)
                elif obj_type == "Checkpoint":
                    self.addItem(Checkpoint(x, y, self.event_bus))
        except FileNotFoundError:
            pass

    def keyPressEvent(self, event):
        self.keyPressed.add(event.key())

    def keyReleaseEvent(self, event):
        if not event.isAutoRepeat(): self.keyPressed.discard(event.key())

    def respawn_players(self, fire_died, water_died):
        if fire_died and self.fire:
            self.fire.setPos(*self.spawn_fire)
            self.fire.velocity_x = self.fire.velocity_y = 0
        if water_died and self.water:
            self.water.setPos(*self.spawn_water)
            self.water.velocity_x = self.water.velocity_y = 0

    def game_tick(self):
        fire_died = self.fire and self.fire.check_death()
        water_died = self.water and self.water.check_death()
        if fire_died or water_died: self.respawn_players(fire_died, water_died); return

        for item in self.items():
            if isinstance(item, GameObject): item.tick(self.keyPressed)

        if self.my_type == "FireBoy" and self.fire and self.fire.is_local:
            self.network.send_position(self.fire.x(), self.fire.y(), self.my_type, self.my_nick)
        elif self.my_type == "WaterGirl" and self.water and self.water.is_local:
            self.network.send_position(self.water.x(), self.water.y(), self.my_type, self.my_nick)


class EditorCanvas(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.cell_size = 20
        self.setFixedSize(COLS * self.cell_size, ROWS * self.cell_size)
        self.current_tool = 'X'
        self.current_group_id = 1
        self.current_rise_tiles = 3

        self.map_data = [[' ' for _ in range(COLS)] for _ in range(ROWS)]
        for x in range(COLS): self.map_data[0][x] = 'X'; self.map_data[ROWS - 1][x] = 'X'
        for y in range(ROWS): self.map_data[y][0] = 'X'; self.map_data[y][COLS - 1] = 'X'

    def paintEvent(self, event):
        painter = QPainter(self)
        for y in range(ROWS):
            for x in range(COLS):
                rect = QRect(x * self.cell_size, y * self.cell_size, self.cell_size, self.cell_size)
                cell = self.map_data[y][x]
                if cell == 'X':
                    painter.fillRect(rect, QColor("#454545"))
                elif cell == 'A':
                    painter.fillRect(rect, QColor("#4CAF50"))
                elif cell == 'L':
                    painter.fillRect(rect, QColor("#F44336"))
                elif cell == 'P':
                    painter.fillRect(rect, QColor("#2196F3"))
                else:
                    painter.fillRect(rect, QColor("#1e1e1e"))
                painter.setPen(QPen(QColor(50, 50, 50)))
                painter.drawRect(rect)

        for y in range(ROWS):
            for x in range(COLS):
                cell = self.map_data[y][x]
                if isinstance(cell, dict):
                    rect = QRect(x * self.cell_size, y * self.cell_size, self.cell_size, self.cell_size)
                    t = cell['type']
                    if t == "FireBoy":
                        r = QRect(int(x * self.cell_size), int(y * self.cell_size - self.cell_size * 0.3),
                                  int(self.cell_size * 0.8), int(self.cell_size * 1.3))
                        painter.fillRect(r, QColor("#F44336"))
                    elif t == "WaterGirl":
                        r = QRect(int(x * self.cell_size), int(y * self.cell_size - self.cell_size * 0.3),
                                  int(self.cell_size * 0.8), int(self.cell_size * 1.3))
                        painter.fillRect(r, QColor("#00BCD4"))
                    elif t == "FireDoor":
                        tall_rect = QRect(x * self.cell_size, (y - 1) * self.cell_size, self.cell_size,
                                          self.cell_size * 2)
                        painter.fillRect(tall_rect, QColor(20, 20, 20, 200))
                        painter.setPen(QPen(QColor("#F44336"), 2))
                        painter.drawRect(tall_rect);
                        painter.setFont(QFont("Arial", 10, QFont.Bold))
                        painter.drawText(tall_rect, Qt.AlignCenter, "D")
                    elif t == "WaterDoor":
                        tall_rect = QRect(x * self.cell_size, (y - 1) * self.cell_size, self.cell_size,
                                          self.cell_size * 2)
                        painter.fillRect(tall_rect, QColor(20, 20, 20, 200))
                        painter.setPen(QPen(QColor("#00BCD4"), 2))
                        painter.drawRect(tall_rect)
                        painter.setFont(QFont("Arial", 10, QFont.Bold))
                        painter.drawText(tall_rect, Qt.AlignCenter, "D")
                    elif t == "Button":
                        painter.fillRect(rect.adjusted(0, int(self.cell_size * 0.6), 0, 0), QColor("#E91E63"))
                    elif t == "Lever":
                        painter.fillRect(rect.adjusted(int(self.cell_size * 0.375), 0, -int(self.cell_size * 0.375), 0),
                                         QColor("#880E4F"))
                    elif t == "Elevator":
                        r = rect.adjusted(0, 0, 0, -self.cell_size // 2)
                        painter.fillRect(r, QColor("#E91E63"))
                        painter.setPen(Qt.white)
                        painter.setFont(QFont("Arial", 8, QFont.Bold))
                        painter.drawText(r, Qt.AlignCenter, "E")
                    elif t == "PushableBox":
                        painter.fillRect(rect, QColor("#FFA000"))
                    elif t == "Checkpoint":
                        painter.setPen(Qt.white)
                        painter.setFont(QFont("Arial", 12, QFont.Bold))
                        painter.drawText(rect, Qt.AlignCenter, "C")

    def remove_duplicates(self, entity_type):
        for y in range(ROWS):
            for x in range(COLS):
                if isinstance(self.map_data[y][x], dict) and self.map_data[y][x]['type'] == entity_type:
                    self.map_data[y][x] = ' '

    def mousePressEvent(self, event):
        self.handle_mouse(event)

    def mouseMoveEvent(self, event):
        self.handle_mouse(event)

    def handle_mouse(self, event):
        x = int(event.position().x() // self.cell_size)
        y = int(event.position().y() // self.cell_size)
        if 0 <= x < COLS and 0 <= y < ROWS:
            if event.buttons() & Qt.LeftButton:
                if self.current_tool in ['X', 'A', 'L', 'P', ' ']:
                    self.map_data[y][x] = self.current_tool
                else:
                    if self.current_tool in ["FireBoy", "WaterGirl", "FireDoor", "WaterDoor"]: self.remove_duplicates(
                        self.current_tool)
                    data = {'type': self.current_tool}
                    if self.current_tool in ["Button", "Lever", "Elevator"]: data['group_id'] = self.current_group_id
                    if self.current_tool == "Elevator": data['rise_tiles'] = self.current_rise_tiles
                    self.map_data[y][x] = data
            elif event.buttons() & Qt.RightButton:
                self.map_data[y][x] = ' '
            self.update()


class LevelEditorWidget(QWidget):
    def __init__(self, main_window):
        super().__init__()
        self.main_window = main_window
        layout = QHBoxLayout(self)
        self.canvas = EditorCanvas()
        layout.addWidget(self.canvas)
        tools_layout = QVBoxLayout()
        tools_layout.setAlignment(Qt.AlignTop)

        title = QLabel("Narzędzia Edytora")
        title.setStyleSheet("font-size: 20px; font-weight: bold; color: white;")
        tools_layout.addWidget(title)

        tools = [
            ("Ściana (X)", 'X'), ("Gumka", ' '), ("Kwas (A)", 'A'),
            ("Lawa (L)", 'L'), ("Woda (P)", 'P'), ("FireBoy", "FireBoy"),
            ("WaterGirl", "WaterGirl"), ("Drzwi Ognia", "FireDoor"),
            ("Drzwi Wody", "WaterDoor"), ("Skrzynka", "PushableBox"),
            ("Checkpoint", "Checkpoint"), ("Przycisk", "Button"),
            ("Dźwignia", "Lever"), ("Winda", "Elevator")
        ]

        for name, tool_id in tools:
            btn = QPushButton(name)
            btn.clicked.connect(lambda checked=False, t=tool_id: self.select_tool(t))
            tools_layout.addWidget(btn)

        tools_layout.addSpacing(20)
        lbl_group = QLabel("ID Grupy:")
        lbl_group.setStyleSheet("color: white;")
        tools_layout.addWidget(lbl_group)
        self.group_spin = QSpinBox()
        self.group_spin.setRange(1, 99)
        self.group_spin.valueChanged.connect(self.update_params)
        tools_layout.addWidget(self.group_spin)

        lbl_rise = QLabel("Zasięg Windy:")
        lbl_rise.setStyleSheet("color: white;")
        tools_layout.addWidget(lbl_rise)
        self.rise_spin = QSpinBox()
        self.rise_spin.setRange(1, 20)
        self.rise_spin.setValue(3)
        self.rise_spin.valueChanged.connect(self.update_params)
        tools_layout.addWidget(self.rise_spin)
        tools_layout.addStretch()

        btn_save = QPushButton("ZAPISZ MAPĘ")
        btn_save.setStyleSheet("background-color: #4CAF50; color: white; padding: 10px; font-weight: bold;")
        btn_save.clicked.connect(self.save_map)
        tools_layout.addWidget(btn_save)

        btn_back = QPushButton("Wróć do Menu")
        btn_back.clicked.connect(
            lambda: self.main_window.stacked_widget.setCurrentWidget(self.main_window.main_menu_widget))
        tools_layout.addWidget(btn_back)
        layout.addLayout(tools_layout)

    def select_tool(self, tool_id):
        self.canvas.current_tool = tool_id

    def update_params(self):
        self.canvas.current_group_id = self.group_spin.value()
        self.canvas.current_rise_tiles = self.rise_spin.value()

    def save_map(self):
        has_fire = has_water = has_fdoor = has_wdoor = False
        for row in self.canvas.map_data:
            for cell in row:
                if isinstance(cell, dict):
                    t = cell['type']
                    if t == "FireBoy": has_fire = True
                    if t == "WaterGirl": has_water = True
                    if t == "FireDoor": has_fdoor = True
                    if t == "WaterDoor": has_wdoor = True

        if not (has_fire and has_water and has_fdoor and has_wdoor):
            QMessageBox.warning(self, "Błąd", "Mapa musi posiadać FireBoy'a, WaterGirl i drzwi!")
            return

        grid_output, entities_output = [], []
        for y in range(ROWS):
            row_str = ""
            for x in range(COLS):
                cell = self.canvas.map_data[y][x]
                if isinstance(cell, str):
                    row_str += cell
                else:
                    row_str += ' '
                    ent = cell.copy()
                    ent['x'], ent['y'] = x, y
                    entities_output.append(ent)
            grid_output.append(row_str)

        output_data = {"grid": grid_output, "entities": entities_output}
        if not os.path.exists("maps"): os.makedirs("maps")
        filename, _ = QFileDialog.getSaveFileName(self, "Zapisz mapę", "maps/", "JSON Files (*.json)")
        if filename:
            with open(filename, 'w') as f: json.dump(output_data, f, indent=4)
            self.main_window.refresh_map_list()
            self.main_window.stacked_widget.setCurrentWidget(self.main_window.main_menu_widget)


class MainWindow(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Ogień i Woda")
        self.resize(1000, 700)
        self.setStyleSheet("""
            QWidget { background-color: #1e1e1e; color: #ffffff; font-family: 'Segoe UI', Arial, sans-serif; }
            QPushButton { background-color: #3a3a3a; border: 2px solid #555555; border-radius: 6px; padding: 8px 12px; font-size: 14px; min-width: 250px; }
            QPushButton:hover { background-color: #4a4a4a; border-color: #777777; }
            QPushButton:pressed { background-color: #2a2a2a; }
            QSpinBox, QLineEdit, QComboBox { background-color: #3a3a3a; border: 1px solid #555; padding: 5px; border-radius: 4px; color: white; font-size: 16px;}
            QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }
            QMessageBox { background-color: #2b2b2b; }
        """)

        self.stacked_widget = QStackedWidget(self)
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.addWidget(self.stacked_widget)
        self.scene = None
        self.login_widget = None
        self.current_map = None
        self.nick_input = None
        self.char_combo = None
        self.main_menu_widget = None
        self.level_complete_widget = None
        self.level_select_widget = None
        self.level_select_layout = None
        self.scroll_area = None
        self.scroll_content = None
        self.scroll_layout = None
        self.btn_pause = None
        self.game_widget = None
        self.view = None
        self.pause_menu_widget = None
        if not os.path.exists("maps"): os.makedirs("maps")

        self.init_login_screen()
        self.init_main_menu()
        self.init_level_select()
        self.init_game_ui()
        self.init_pause_menu()
        self.init_level_complete_menu()

        self.editor_widget = LevelEditorWidget(self)
        self.stacked_widget.addWidget(self.editor_widget)
        self.stacked_widget.setCurrentWidget(self.login_widget)

    def init_login_screen(self):
        self.login_widget = QWidget()
        layout = QVBoxLayout(self.login_widget)
        layout.setAlignment(Qt.AlignCenter)
        title = QLabel("Witaj w grze")
        title.setStyleSheet("font-size: 54px; font-weight: bold; margin-bottom: 10px; background: transparent;")
        layout.addWidget(title, alignment=Qt.AlignCenter)
        subtitle = QLabel("Podaj swój nick i wybierz postać, aby dołączyć.")
        subtitle.setStyleSheet("font-size: 18px; color: #aaaaaa; margin-bottom: 40px; background: transparent;")
        layout.addWidget(subtitle, alignment=Qt.AlignCenter)
        form_layout = QHBoxLayout()
        form_layout.setAlignment(Qt.AlignCenter)
        self.nick_input = QLineEdit("Gracz1")
        self.nick_input.setPlaceholderText("Twój Nick")
        self.nick_input.setFixedWidth(200)
        self.char_combo = QComboBox()
        self.char_combo.addItems(["FireBoy", "WaterGirl"])
        self.char_combo.setFixedWidth(200)
        form_layout.addWidget(QLabel("Twój Nick:"))
        form_layout.addWidget(self.nick_input)
        form_layout.addSpacing(30)
        form_layout.addWidget(QLabel("Kim grasz:"))
        form_layout.addWidget(self.char_combo)
        layout.addLayout(form_layout)
        layout.addSpacing(50)
        btn_next = QPushButton("Wejdź do Menu")
        btn_next.setMinimumSize(300, 60)
        btn_next.setStyleSheet("font-size: 24px; font-weight: bold; background-color: #4CAF50; color: white;")
        btn_next.clicked.connect(lambda: self.stacked_widget.setCurrentWidget(self.main_menu_widget))
        layout.addWidget(btn_next, alignment=Qt.AlignCenter)
        self.stacked_widget.addWidget(self.login_widget)

    def init_main_menu(self):
        self.main_menu_widget = QWidget()
        layout = QVBoxLayout(self.main_menu_widget)
        layout.setAlignment(Qt.AlignCenter)
        title = QLabel("Ogień i Woda: Sieć")
        title.setStyleSheet("font-size: 64px; font-weight: bold; margin-bottom: 50px; background: transparent;")
        layout.addWidget(title, alignment=Qt.AlignCenter)
        btn_play = QPushButton("Graj")
        btn_play.setMinimumSize(300, 60)
        btn_play.setStyleSheet("font-size: 24px; font-weight: bold;")
        btn_play.clicked.connect(lambda: self.stacked_widget.setCurrentWidget(self.level_select_widget));
        layout.addWidget(btn_play, alignment=Qt.AlignCenter)
        btn_edit = QPushButton("Edytuj poziom")
        btn_edit.setMinimumSize(300, 60);
        btn_edit.setStyleSheet("font-size: 24px; font-weight: bold;")
        btn_edit.clicked.connect(lambda: self.stacked_widget.setCurrentWidget(self.editor_widget));
        layout.addWidget(btn_edit, alignment=Qt.AlignCenter)
        btn_back_to_login = QPushButton("Zmień Postać/Nick")
        btn_back_to_login.setMinimumSize(300, 60)
        btn_back_to_login.setStyleSheet("font-size: 24px; font-weight: bold;")
        btn_back_to_login.clicked.connect(lambda: self.stacked_widget.setCurrentWidget(self.login_widget));
        layout.addWidget(btn_back_to_login, alignment=Qt.AlignCenter)
        btn_exit = QPushButton("Wyjdź")
        btn_exit.setMinimumSize(300, 60)
        btn_exit.setStyleSheet("font-size: 24px; font-weight: bold;")
        btn_exit.clicked.connect(self.close)
        layout.addWidget(btn_exit, alignment=Qt.AlignCenter)
        self.stacked_widget.addWidget(self.main_menu_widget)

    def init_level_select(self):
        self.level_select_widget = QWidget()
        self.level_select_layout = QVBoxLayout(self.level_select_widget)
        self.level_select_layout.setAlignment(Qt.AlignCenter)
        title = QLabel("Wybierz poziom")
        title.setStyleSheet("font-size: 48px; font-weight: bold; margin-bottom: 30px; background: transparent;")
        self.level_select_layout.addWidget(title, alignment=Qt.AlignCenter)
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setMinimumWidth(500)
        self.scroll_content = QWidget()
        self.scroll_layout = QVBoxLayout(self.scroll_content)
        self.scroll_layout.setAlignment(Qt.AlignTop)
        self.scroll_area.setWidget(self.scroll_content)
        self.level_select_layout.addWidget(self.scroll_area, alignment=Qt.AlignCenter)
        btn_back = QPushButton("Powrót")
        btn_back.setMinimumSize(300, 60)
        btn_back.setStyleSheet("font-size: 24px; font-weight: bold; margin-top: 20px;")
        btn_back.clicked.connect(lambda: self.stacked_widget.setCurrentWidget(self.main_menu_widget))
        self.level_select_layout.addWidget(btn_back, alignment=Qt.AlignCenter)
        self.refresh_map_list()
        self.stacked_widget.addWidget(self.level_select_widget)

    def refresh_map_list(self):
        for i in reversed(range(self.scroll_layout.count())): self.scroll_layout.itemAt(i).widget().setParent(None)
        if not os.path.exists("maps"): os.makedirs("maps")
        maps = [f for f in os.listdir("maps") if f.endswith(".json")]
        if not maps:
            lbl = QLabel("Brak map w folderze 'maps'!")
            lbl.setStyleSheet("font-size: 20px; color: gray; background: transparent;")
            self.scroll_layout.addWidget(lbl, alignment=Qt.AlignCenter)
            return
        for m in maps:
            btn = QPushButton(m)
            btn.setMinimumHeight(50)
            btn.setStyleSheet("font-size: 18px;")
            btn.clicked.connect(lambda checked=False, map_name=m: self.start_game(os.path.join("maps", map_name)))
            self.scroll_layout.addWidget(btn)

    def init_game_ui(self):
        self.game_widget = QWidget()
        layout = QVBoxLayout(self.game_widget)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        top_bar = QHBoxLayout()
        top_bar.setContentsMargins(10, 10, 10, 10)
        self.btn_pause = QPushButton("Pauza / Zakończ")
        self.btn_pause.setMinimumSize(150, 40)
        self.btn_pause.setStyleSheet("font-size: 16px; font-weight: bold; background-color: #3a3a3a;")
        self.btn_pause.clicked.connect(self.pause_game)
        top_bar.addStretch()
        top_bar.addWidget(self.btn_pause)
        self.view = QGraphicsView()
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setStyleSheet("border: none; background: #111111;")
        layout.addLayout(top_bar)
        layout.addWidget(self.view)
        self.stacked_widget.addWidget(self.game_widget)

    def init_pause_menu(self):
        self.pause_menu_widget = QWidget()
        layout = QVBoxLayout(self.pause_menu_widget)
        layout.setAlignment(Qt.AlignCenter)
        title = QLabel("GRA ZAPAUZOWANA")
        title.setStyleSheet(
            "font-size: 64px; font-weight: bold; color: #FF9800; margin-bottom: 50px; background: transparent;")
        layout.addWidget(title, alignment=Qt.AlignCenter)
        btn_resume = QPushButton("Wznów")
        btn_resume.setMinimumSize(400, 60)
        btn_resume.setStyleSheet("font-size: 24px; font-weight: bold;")
        btn_resume.clicked.connect(self.resume_game)
        layout.addWidget(btn_resume, alignment=Qt.AlignCenter)
        btn_main = QPushButton("Wyjdź do menu głównego")
        btn_main.setMinimumSize(400, 60)
        btn_main.setStyleSheet("font-size: 24px; font-weight: bold;")
        btn_main.clicked.connect(self.exit_to_main)
        layout.addWidget(btn_main, alignment=Qt.AlignCenter)
        self.stacked_widget.addWidget(self.pause_menu_widget)

    def init_level_complete_menu(self):
        self.level_complete_widget = QWidget()
        layout = QVBoxLayout(self.level_complete_widget)
        layout.setAlignment(Qt.AlignCenter)
        title = QLabel("POZIOM UKOŃCZONY!")
        title.setStyleSheet(
            "font-size: 64px; font-weight: bold; color: #4CAF50; margin-bottom: 50px; background: transparent;")
        layout.addWidget(title, alignment=Qt.AlignCenter)
        btn_main = QPushButton("Wróć do menu głównego")
        btn_main.setMinimumSize(400, 60)
        btn_main.setStyleSheet("font-size: 24px; font-weight: bold;")
        btn_main.clicked.connect(self.exit_to_main)
        layout.addWidget(btn_main, alignment=Qt.AlignCenter)
        self.stacked_widget.addWidget(self.level_complete_widget)

    def start_game(self, map_file):
        if self.scene: self.scene.stop_network(); self.scene.timer.stop(); self.scene.deleteLater()
        self.current_map = map_file
        my_nick = self.nick_input.text()
        my_type = self.char_combo.currentText()
        self.scene = GameScene(map_file, my_nick, my_type)
        self.scene.level_completed.connect(self.on_level_completed)
        self.view.setScene(self.scene)
        self.view.fitInView(self.scene.sceneRect(), Qt.KeepAspectRatio)
        self.stacked_widget.setCurrentWidget(self.game_widget)
        self.view.setFocus()

    def pause_game(self):
        if self.scene: self.scene.timer.stop()
        self.stacked_widget.setCurrentWidget(self.pause_menu_widget)

    def resume_game(self):
        if self.scene: self.scene.timer.start()
        self.stacked_widget.setCurrentWidget(self.game_widget)
        self.view.setFocus()

    def on_level_completed(self):
        self.stacked_widget.setCurrentWidget(self.level_complete_widget)

    def exit_to_main(self):
        if self.scene: self.scene.stop_network(); self.scene.timer.stop(); self.scene.deleteLater(); self.scene = None; self.view.setScene(
            None)
        self.stacked_widget.setCurrentWidget(self.main_menu_widget)

    def closeEvent(self, event):
        if self.scene: self.scene.stop_network()
        super().closeEvent(event)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        if self.scene: self.view.fitInView(self.scene.sceneRect(), Qt.KeepAspectRatio)


if __name__ == '__main__':
    app = QApplication([])
    window = MainWindow()
    window.show()
    app.exec()