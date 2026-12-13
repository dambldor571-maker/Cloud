# Assembles every part of the Mezha infantryman into modelling bodies.
import garments, gear, headgear, hands


def build_bodies(only=None):
    bodies = [garments.make_shirt(), garments.make_trousers(), garments.make_balaclava(),
              garments.make_boot('R'), garments.make_boot('L'),
              headgear.make_helmet(), headgear.make_headset(), *headgear.make_goggles(),
              gear.make_vest(), *gear.make_vest_pouches(), gear.make_belt(), *gear.make_belt_pouches(),
              gear.make_backpack(), gear.make_kneepad('R'), gear.make_kneepad('L'),
              gear.make_armband('R'), gear.make_armband('L'), *hands.make_hands()]
    if only:
        names = only.split(',')
        bodies = [b for b in bodies if b.name in names or b.group in names]
    return bodies
