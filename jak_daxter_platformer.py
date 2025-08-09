"""
A simple 2D platformer inspired by the Jak and Daxter series.

This game uses the pygame library to implement a side‑scrolling platformer set
in Haven City. The player controls a character with three distinct forms:

  * **Normal Jak** – standard movement and jump.
  * **Dark Jak** – can smash through special dark barriers.
  * **Light Jak** – grants a double jump and allows standing on light platforms.

Use the arrow keys (or A/D) to move left/right and the space bar to jump.
Press the **Z** key to toggle Dark Jak and the **X** key to toggle Light Jak.
Each powered form drains its respective energy meter; if a meter is empty the
character will revert back to the normal form. Energy slowly regenerates when
not in use.

This file is self contained. To run the game install ``pygame`` (e.g.
``pip install pygame``) and execute this script with Python 3.11 or newer:

    python jak_daxter_platformer.py

The level defined below is very simple and serves as a template for
experimentation. You can modify the lists in ``build_level`` to add new
platforms, barriers and light platforms to create your own Haven City
challenges.
"""

import sys
from dataclasses import dataclass
from typing import List

import pygame


# -----------------------------------------------------------------------------
# Constants
# -----------------------------------------------------------------------------

SCREEN_WIDTH = 960
SCREEN_HEIGHT = 540
FPS = 60

PLAYER_WIDTH = 40
PLAYER_HEIGHT = 60
PLAYER_SPEED = 4
JUMP_STRENGTH = -11
GRAVITY = 0.5

MAX_DARK_ENERGY = 100
MAX_LIGHT_ENERGY = 100
ENERGY_DRAIN_RATE = 0.5   # energy drained per frame when using a power
ENERGY_REGEN_RATE = 0.2   # energy regenerated per frame when not using a power


# -----------------------------------------------------------------------------
# Utility dataclasses
# -----------------------------------------------------------------------------

@dataclass
class RectObject:
    """Simple dataclass to hold a rectangle and a color for drawing."""
    rect: pygame.Rect
    color: pygame.Color

    def draw(self, surface: pygame.Surface):
        pygame.draw.rect(surface, self.color, self.rect)


# -----------------------------------------------------------------------------
# Player class
# -----------------------------------------------------------------------------

class Player(pygame.sprite.Sprite):
    """
    The player sprite. Handles movement, state switching and collisions.

    Attributes
    ----------
    state : str
        One of "normal", "dark" or "light". Determines available abilities.
    dark_energy : float
        Energy remaining for Dark Jak. Depletes when in dark form.
    light_energy : float
        Energy remaining for Light Jak. Depletes when in light form.
    on_ground : bool
        Whether the player is currently standing on a surface.
    can_double_jump : bool
        In light form, set to True after the first jump, consumed when used.
    """

    def __init__(self, pos: tuple):
        super().__init__()
        # create simple colored surfaces for each state
        self.images: dict[str, pygame.Surface] = {
            "normal": pygame.Surface((PLAYER_WIDTH, PLAYER_HEIGHT), pygame.SRCALPHA),
            "dark": pygame.Surface((PLAYER_WIDTH, PLAYER_HEIGHT), pygame.SRCALPHA),
            "light": pygame.Surface((PLAYER_WIDTH, PLAYER_HEIGHT), pygame.SRCALPHA),
        }
        # Fill different colors: normal (brownish), dark (purple), light (yellow)
        self.images["normal"].fill((200, 170, 110))
        self.images["dark"].fill((90, 0, 150))
        self.images["light"].fill((230, 230, 80))

        self.state: str = "normal"
        self.image: pygame.Surface = self.images[self.state]
        self.rect: pygame.Rect = self.image.get_rect(topleft=pos)

        # Physics
        self.vel = pygame.Vector2(0, 0)
        self.on_ground: bool = False
        self.can_double_jump: bool = False

        # Energy meters
        self.dark_energy: float = MAX_DARK_ENERGY
        self.light_energy: float = MAX_LIGHT_ENERGY

    def switch_state(self, new_state: str):
        """Switch to a different form if energy permits."""
        # Already in that state? Do nothing
        if new_state == self.state:
            return
        if new_state == "dark" and self.dark_energy > 0:
            self.state = "dark"
        elif new_state == "light" and self.light_energy > 0:
            self.state = "light"
            self.can_double_jump = True
        else:
            # fallback to normal if energy insufficient
            self.state = "normal"
        self.image = self.images[self.state]

    def revert_to_normal(self):
        """Return to the normal form."""
        if self.state != "normal":
            self.state = "normal"
            self.image = self.images[self.state]

    def handle_input(self):
        """Handle keyboard input for movement and state switching."""
        keys = pygame.key.get_pressed()
        # Horizontal movement
        self.vel.x = 0
        if keys[pygame.K_LEFT] or keys[pygame.K_a]:
            self.vel.x = -PLAYER_SPEED
        if keys[pygame.K_RIGHT] or keys[pygame.K_d]:
            self.vel.x = PLAYER_SPEED
        # Jump
        if (keys[pygame.K_SPACE] or keys[pygame.K_w] or keys[pygame.K_UP]):
            # If on ground, jump
            if self.on_ground:
                self.vel.y = JUMP_STRENGTH
                self.on_ground = False
                self.can_double_jump = (self.state == "light")
            else:
                # If in light form and double jump available
                if self.state == "light" and self.can_double_jump:
                    self.vel.y = JUMP_STRENGTH
                    self.can_double_jump = False
        # State switching keys: Z for dark, X for light
        if keys[pygame.K_z]:
            self.switch_state("dark")
        elif keys[pygame.K_x]:
            self.switch_state("light")
        else:
            # automatically revert if not holding Z/X or energy depleted
            pass

    def apply_gravity(self):
        """Apply gravity to the vertical velocity."""
        self.vel.y += GRAVITY
        # Cap the falling speed to prevent tunneling through thin platforms
        if self.vel.y > 12:
            self.vel.y = 12

    def update_energy(self):
        """Drain or regenerate energy depending on the current state."""
        if self.state == "dark":
            self.dark_energy = max(self.dark_energy - ENERGY_DRAIN_RATE, 0)
            # If energy depleted, revert
            if self.dark_energy <= 0:
                self.revert_to_normal()
        elif self.state == "light":
            self.light_energy = max(self.light_energy - ENERGY_DRAIN_RATE, 0)
            if self.light_energy <= 0:
                self.revert_to_normal()
        else:
            # Regenerate energies when in normal form
            self.dark_energy = min(self.dark_energy + ENERGY_REGEN_RATE, MAX_DARK_ENERGY)
            self.light_energy = min(self.light_energy + ENERGY_REGEN_RATE, MAX_LIGHT_ENERGY)

    def move_and_collide(self, collidables: List[RectObject], dark_walls: List[RectObject]):
        """Move the player by its velocity and resolve collisions.

        Parameters
        ----------
        collidables: list of RectObject
            Surfaces the player can stand on (platforms + light platforms when active).
        dark_walls: list of RectObject
            Dark barriers that can be smashed in dark form. They are collidable until
            removed.
        """
        # Horizontal movement
        self.rect.x += int(self.vel.x)
        # Check horizontal collisions with both collidable platforms and dark walls
        for obj in collidables + dark_walls:
            if self.rect.colliderect(obj.rect):
                if self.vel.x > 0:  # moving right; hit object's left side
                    self.rect.right = obj.rect.left
                elif self.vel.x < 0:  # moving left; hit object's right side
                    self.rect.left = obj.rect.right
                self.vel.x = 0
        # Vertical movement
        self.rect.y += int(self.vel.y)
        self.on_ground = False
        for obj in collidables + dark_walls:
            if self.rect.colliderect(obj.rect):
                if self.vel.y > 0:  # falling; landed on top
                    self.rect.bottom = obj.rect.top
                    self.vel.y = 0
                    self.on_ground = True
                    self.can_double_jump = (self.state == "light")
                elif self.vel.y < 0:  # jumping; hit head on bottom of platform
                    self.rect.top = obj.rect.bottom
                    self.vel.y = 0
        # Keep the player within the level boundaries horizontally
        if self.rect.left < 0:
            self.rect.left = 0
        if self.rect.right > LEVEL_WIDTH:
            self.rect.right = LEVEL_WIDTH

        # Smash dark walls if in dark state and colliding from any direction
        if self.state == "dark":
            for wall in dark_walls[:]:  # iterate over a copy since we may remove
                if self.rect.colliderect(wall.rect):
                    dark_walls.remove(wall)

    def update(self, platforms: List[RectObject], dark_walls: List[RectObject], light_platforms: List[RectObject]):
        """Update the player's physics, energy and handle collisions."""
        # Handle input and apply gravity
        self.handle_input()
        self.apply_gravity()
        self.update_energy()

        # Determine which collidables to use: normal platforms always plus light ones when in light
        if self.state == "light":
            collidables = platforms + light_platforms
        else:
            collidables = platforms

        # Move and resolve collisions
        self.move_and_collide(collidables, dark_walls)


# -----------------------------------------------------------------------------
# Level / Game logic
# -----------------------------------------------------------------------------

# Define a simple level width (scrolling environment)
LEVEL_WIDTH = 2400
LEVEL_HEIGHT = SCREEN_HEIGHT


def build_level() -> tuple[list[RectObject], list[RectObject], list[RectObject]]:
    """
    Create the layout of platforms, dark walls and light platforms.

    Returns
    -------
    platforms : list of RectObject
        Solid surfaces that the player can stand on in any form.
    dark_walls : list of RectObject
        Barriers that only Dark Jak can smash through.
    light_platforms : list of RectObject
        Platforms that only Light Jak can stand on. When in other forms these
        platforms are intangible.
    """
    platforms: list[RectObject] = []
    dark_walls: list[RectObject] = []
    light_platforms: list[RectObject] = []

    # Ground platform across the entire width
    ground = RectObject(
        rect=pygame.Rect(0, SCREEN_HEIGHT - 40, LEVEL_WIDTH, 40),
        color=pygame.Color(100, 100, 100),
    )
    platforms.append(ground)

    # Some elevated platforms (brown)
    platform_positions = [
        (300, 420, 200, 20),
        (700, 350, 200, 20),
        (1100, 450, 200, 20),
        (1400, 320, 200, 20),
        (1800, 400, 200, 20),
    ]
    for x, y, w, h in platform_positions:
        platforms.append(
            RectObject(rect=pygame.Rect(x, y, w, h), color=pygame.Color(139, 69, 19))
        )

    # Dark walls (purple) that require Dark Jak to smash
    dark_wall_positions = [
        (550, SCREEN_HEIGHT - 100, 50, 100),  # near the ground
        (1250, 380, 50, 140),
        (1650, SCREEN_HEIGHT - 180, 50, 180),
    ]
    for x, y, w, h in dark_wall_positions:
        dark_walls.append(
            RectObject(rect=pygame.Rect(x, y, w, h), color=pygame.Color(90, 0, 150))
        )

    # Light platforms (gold) only accessible in light form
    light_platform_positions = [
        (500, 260, 200, 20),
        (1000, 200, 200, 20),
        (1500, 250, 200, 20),
        (2000, 220, 200, 20),
    ]
    for x, y, w, h in light_platform_positions:
        light_platforms.append(
            RectObject(rect=pygame.Rect(x, y, w, h), color=pygame.Color(230, 230, 80))
        )

    return platforms, dark_walls, light_platforms


def draw_energy_bar(surface: pygame.Surface, x: int, y: int, width: int, height: int, ratio: float, color: pygame.Color, label: str):
    """Draw a labeled energy bar on the screen."""
    # Outline
    pygame.draw.rect(surface, (0, 0, 0), (x - 2, y - 2, width + 4, height + 4), border_radius=3)
    # Background
    pygame.draw.rect(surface, (40, 40, 40), (x, y, width, height), border_radius=2)
    # Filled portion
    inner_width = int(width * ratio)
    pygame.draw.rect(surface, color, (x, y, inner_width, height), border_radius=2)
    # Label
    font = pygame.font.SysFont(None, 16)
    text = font.render(label, True, (255, 255, 255))
    surface.blit(text, (x + 4, y + height + 2))


def main():
    """Main entry point for the game."""
    pygame.init()
    screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
    pygame.display.set_caption("Haven City – Jak & Daxter Platformer")
    clock = pygame.time.Clock()

    # Build level objects
    platforms, dark_walls, light_platforms = build_level()
    player = Player((50, SCREEN_HEIGHT - 100 - PLAYER_HEIGHT))

    # Camera offset for scrolling
    camera_x = 0

    running = True
    while running:
        dt = clock.tick(FPS) / 1000.0  # delta time in seconds (unused but available)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False

        # Update player state
        player.update(platforms, dark_walls, light_platforms)

        # Update camera: follow player horizontally with some dead zone
        camera_target_x = player.rect.centerx - SCREEN_WIDTH // 2
        # Clamp camera within level bounds
        camera_x = max(0, min(camera_target_x, LEVEL_WIDTH - SCREEN_WIDTH))

        # Clear screen with sky color (light blue)
        screen.fill((100, 180, 240))

        # Draw the background city silhouette (optional simple rectangles to simulate skyline)
        # We'll draw some rectangles at various heights to evoke Haven City
        skyline_colors = [
            (150, 150, 180),
            (130, 130, 170),
            (110, 110, 160),
            (90, 90, 150),
        ]
        # Define several building positions
        building_widths = [100, 120, 140, 80, 60, 100, 90]
        x_pos = 0
        import random
        # Reset random seed for consistent skyline across frames
        random.seed(42)
        for width in building_widths:
            height = random.randint(80, 200)
            color = skyline_colors[random.randint(0, len(skyline_colors) - 1)]
            pygame.draw.rect(
                screen,
                color,
                (x_pos - camera_x // 4, SCREEN_HEIGHT - 40 - height, width, height),
            )
            x_pos += width + random.randint(20, 80)

        # Draw platforms, dark walls and light platforms relative to camera
        for platform in platforms:
            adjusted_rect = platform.rect.move(-camera_x, 0)
            pygame.draw.rect(screen, platform.color, adjusted_rect)
        for wall in dark_walls:
            adjusted_rect = wall.rect.move(-camera_x, 0)
            pygame.draw.rect(screen, wall.color, adjusted_rect)
        for plat in light_platforms:
            adjusted_rect = plat.rect.move(-camera_x, 0)
            pygame.draw.rect(screen, plat.color, adjusted_rect)

        # Draw player relative to camera
        player_rect = player.rect.move(-camera_x, 0)
        screen.blit(player.image, player_rect)

        # Draw energy bars
        dark_ratio = player.dark_energy / MAX_DARK_ENERGY
        light_ratio = player.light_energy / MAX_LIGHT_ENERGY
        bar_width = 150
        bar_height = 10
        draw_energy_bar(screen, 20, 20, bar_width, bar_height, dark_ratio, pygame.Color(90, 0, 150), "Dark Energy")
        draw_energy_bar(screen, 20, 50, bar_width, bar_height, light_ratio, pygame.Color(230, 230, 80), "Light Energy")

        # Draw current state label
        font = pygame.font.SysFont(None, 24)
        state_text = font.render(f"Form: {player.state.capitalize()}", True, (255, 255, 255))
        screen.blit(state_text, (20, 80))

        pygame.display.flip()

    pygame.quit()


if __name__ == "__main__":
    main()
