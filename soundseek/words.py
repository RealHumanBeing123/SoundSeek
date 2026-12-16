"""From the words you type to the sound types the AI knows (521 of them, e.g. "Dog", "Siren", "Rain", "Typing").

Three helps, strongest first:
  1. a list of everyday words and what they mean in sound terms ("barking" -> Bark, Dog, Bow-wow ...),
  2. words that appear in the sound type's own name ("police siren" -> Police car (siren), Siren),
  3. small typing mistakes are forgiven ("sirne" still finds Siren).
"""
import difflib
import re

from . import model

# everyday word -> exact names of sound types (checked by the tests: every name must exist)
SYNONYMS = {
    "dog": ["Dog", "Bark", "Bow-wow", "Growling", "Howl", "Yip", "Whimper (dog)", "Canidae, dogs, wolves"],
    "puppy": ["Yip", "Whimper (dog)", "Dog"], "wolf": ["Howl", "Canidae, dogs, wolves"], "barking": ["Bark", "Dog", "Bow-wow"],
    "woof": ["Bow-wow", "Bark", "Dog"], "growl": ["Growling"], "cat": ["Cat", "Meow", "Purr", "Hiss", "Caterwaul"],
    "kitten": ["Meow", "Cat"], "meowing": ["Meow", "Cat"], "purring": ["Purr"],
    "horse": ["Horse", "Neigh, whinny", "Clip-clop"], "cow": ["Cattle, bovinae", "Moo"], "mooing": ["Moo"], "pig": ["Pig", "Oink"],
    "sheep": ["Sheep", "Bleat"], "goat": ["Goat", "Bleat"], "rooster": ["Chicken, rooster", "Crowing, cock-a-doodle-doo"],
    "chicken": ["Chicken, rooster", "Cluck", "Fowl"], "hen": ["Chicken, rooster", "Cluck"], "duck": ["Duck", "Quack"],
    "goose": ["Goose", "Honk"], "turkey": ["Turkey", "Gobble"], "bird": ["Bird", "Bird vocalization, bird call, bird song", "Chirp, tweet"],
    "birds": ["Bird", "Bird vocalization, bird call, bird song", "Chirp, tweet"], "birdsong": ["Bird vocalization, bird call, bird song", "Chirp, tweet"],
    "chirping": ["Chirp, tweet", "Bird vocalization, bird call, bird song"], "tweet": ["Chirp, tweet"], "crow": ["Crow", "Caw"],
    "owl": ["Owl", "Hoot"], "pigeon": ["Pigeon, dove", "Coo"], "insect": ["Insect", "Cricket", "Buzz"], "bug": ["Insect"],
    "cricket": ["Cricket"], "crickets": ["Cricket"], "mosquito": ["Mosquito"], "fly": ["Fly, housefly", "Buzz"], "bee": ["Bee, wasp, etc.", "Buzz"],
    "frog": ["Frog", "Croak"], "snake": ["Snake", "Hiss", "Rattle"], "whale": ["Whale vocalization"], "mouse": ["Mouse", "Rodents, rats, mice"],
    "lion": ["Roaring cats (lions, tigers)", "Roar"], "tiger": ["Roaring cats (lions, tigers)", "Roar"], "animal": ["Animal", "Domestic animals, pets", "Wild animals"],
    "pet": ["Domestic animals, pets"], "farm": ["Livestock, farm animals, working animals"],
    "talking": ["Speech", "Conversation"], "speaking": ["Speech", "Narration, monologue"], "voice": ["Speech", "Conversation"], "speech": ["Speech"],
    "conversation": ["Conversation", "Speech"], "chat": ["Conversation", "Chatter"], "people": ["Speech", "Conversation", "Crowd"],
    "man": ["Speech"], "woman": ["Speech"], "child": ["Child speech, kid speaking", "Children playing"], "kid": ["Child speech, kid speaking", "Children playing"],
    "kids": ["Children shouting", "Children playing", "Child speech, kid speaking"], "baby": ["Baby cry, infant cry", "Baby laughter", "Babbling"],
    "crying": ["Crying, sobbing", "Baby cry, infant cry", "Whimper"], "cry": ["Crying, sobbing", "Baby cry, infant cry"], "sobbing": ["Crying, sobbing"],
    "laughing": ["Laughter", "Giggle", "Belly laugh", "Chuckle, chortle"], "laugh": ["Laughter", "Giggle", "Belly laugh"], "giggling": ["Giggle"],
    "shouting": ["Shout", "Yell", "Screaming"], "yelling": ["Yell", "Shout", "Screaming"], "screaming": ["Screaming"], "scream": ["Screaming"],
    "whispering": ["Whispering"], "singing": ["Singing", "Choir", "Vocal music"], "sing": ["Singing"], "singer": ["Singing", "Vocal music"],
    "humming": ["Humming"], "whistling": ["Whistling"], "breathing": ["Breathing", "Pant", "Wheeze"], "snoring": ["Snoring"], "snore": ["Snoring"],
    "coughing": ["Cough"], "sneezing": ["Sneeze"], "sniffing": ["Sniff"], "burp": ["Burping, eructation"], "hiccup": ["Hiccup"],
    "footsteps": ["Walk, footsteps", "Run", "Shuffle"], "walking": ["Walk, footsteps"], "running": ["Run", "Walk, footsteps"], "steps": ["Walk, footsteps"],
    "eating": ["Chewing, mastication", "Biting"], "chewing": ["Chewing, mastication"], "gargling": ["Gargling"], "heartbeat": ["Heart sounds, heartbeat"],
    "clapping": ["Clapping", "Applause", "Hands"], "applause": ["Applause", "Clapping", "Cheering"], "cheering": ["Cheering", "Applause", "Crowd"],
    "crowd": ["Crowd", "Hubbub, speech noise, speech babble", "Cheering"], "snapping": ["Finger snapping"],
    "music": ["Music"], "song": ["Song", "Music", "Singing"], "songs": ["Song", "Music"], "instrument": ["Musical instrument"], "band": ["Music", "Rock music", "Drum kit"],
    "guitar": ["Guitar", "Electric guitar", "Acoustic guitar", "Plucked string instrument", "Strum"], "piano": ["Piano", "Keyboard (musical)", "Electric piano"],
    "keyboard": ["Keyboard (musical)", "Computer keyboard", "Typing"], "drums": ["Drum kit", "Drum", "Snare drum", "Bass drum", "Percussion"],
    "drum": ["Drum", "Drum kit", "Snare drum", "Bass drum"], "violin": ["Violin, fiddle", "Bowed string instrument"], "fiddle": ["Violin, fiddle"],
    "cello": ["Cello"], "trumpet": ["Trumpet", "Brass instrument"], "trombone": ["Trombone", "Brass instrument"], "horn": ["Vehicle horn, car horn, honking", "French horn", "Air horn, truck horn", "Train horn"],
    "saxophone": ["Saxophone"], "sax": ["Saxophone"], "flute": ["Flute"], "clarinet": ["Clarinet"], "harp": ["Harp"], "organ": ["Organ", "Electronic organ"],
    "synth": ["Synthesizer"], "bass": ["Bass guitar", "Bass drum", "Double bass"], "harmonica": ["Harmonica"], "accordion": ["Accordion"], "bagpipes": ["Bagpipes"],
    "cymbal": ["Cymbal", "Hi-hat"], "xylophone": ["Marimba, xylophone"], "tambourine": ["Tambourine"], "gong": ["Gong"],
    "rock": ["Rock music"], "pop": ["Pop music"], "jazz": ["Jazz"], "classical": ["Classical music", "Orchestra"], "opera": ["Opera"], "metal": ["Heavy metal"],
    "techno": ["Techno", "Electronic dance music"], "electronic": ["Electronic music", "Electronica"], "dance": ["Dance music", "Electronic dance music"],
    "hip": ["Hip hop music"], "rap": ["Rapping", "Hip hop music"], "country": ["Country"], "blues": ["Blues"], "reggae": ["Reggae"], "lullaby": ["Lullaby"],
    "orchestra": ["Orchestra", "Classical music"], "choir": ["Choir", "Singing"], "soundtrack": ["Soundtrack music", "Theme music"], "christmas": ["Christmas music", "Jingle bell"],
    "wind": ["Wind", "Wind noise (microphone)"], "windy": ["Wind", "Wind noise (microphone)"], "leaves": ["Rustling leaves"], "storm": ["Thunderstorm", "Thunder", "Rain"],
    "thunder": ["Thunder", "Thunderstorm"], "rain": ["Rain", "Raindrop", "Rain on surface"], "raining": ["Rain", "Raindrop", "Rain on surface"], "rainfall": ["Rain", "Rain on surface"],
    "water": ["Water", "Stream", "Splash, splatter", "Drip", "Pour"], "river": ["Stream", "Water"], "stream": ["Stream", "Water"], "creek": ["Stream"],
    "waterfall": ["Waterfall"], "ocean": ["Ocean", "Waves, surf"], "sea": ["Ocean", "Waves, surf"], "waves": ["Waves, surf", "Ocean"], "beach": ["Waves, surf", "Ocean"],
    "fire": ["Fire", "Crackle"], "fireplace": ["Fire", "Crackle"], "campfire": ["Fire", "Crackle"], "crackling": ["Crackle", "Fire"],
    "car": ["Car", "Motor vehicle (road)", "Vehicle", "Engine", "Car passing by"], "cars": ["Car", "Motor vehicle (road)", "Traffic noise, roadway noise"],
    "traffic": ["Traffic noise, roadway noise", "Motor vehicle (road)", "Car passing by"], "truck": ["Truck", "Air horn, truck horn", "Heavy engine (low frequency)"],
    "bus": ["Bus"], "motorcycle": ["Motorcycle"], "motorbike": ["Motorcycle"], "bike": ["Bicycle", "Motorcycle"], "bicycle": ["Bicycle", "Bicycle bell"],
    "train": ["Train", "Rail transport", "Train horn", "Train whistle", "Railroad car, train wagon", "Train wheels squealing"], "railway": ["Rail transport", "Train"],
    "subway": ["Subway, metro, underground"], "metro": ["Subway, metro, underground"], "plane": ["Fixed-wing aircraft, airplane", "Aircraft", "Aircraft engine"],
    "airplane": ["Fixed-wing aircraft, airplane", "Aircraft", "Aircraft engine"], "aeroplane": ["Fixed-wing aircraft, airplane", "Aircraft"], "jet": ["Jet engine", "Aircraft"],
    "helicopter": ["Helicopter"], "boat": ["Boat, Water vehicle", "Motorboat, speedboat", "Sailboat, sailing ship"], "ship": ["Ship", "Foghorn"], "engine": ["Engine", "Idling", "Accelerating, revving, vroom"],
    "motor": ["Engine", "Medium engine (mid frequency)"], "revving": ["Accelerating, revving, vroom", "Engine"], "idling": ["Idling", "Engine"],
    "honking": ["Vehicle horn, car horn, honking", "Air horn, truck horn"], "beeping": ["Beep, bleep", "Reversing beeps"], "skid": ["Skidding", "Tire squeal"],
    "siren": ["Siren", "Emergency vehicle", "Police car (siren)", "Ambulance (siren)", "Fire engine, fire truck (siren)", "Civil defense siren"],
    "sirens": ["Siren", "Emergency vehicle", "Police car (siren)", "Ambulance (siren)"], "police": ["Police car (siren)", "Siren", "Emergency vehicle"],
    "ambulance": ["Ambulance (siren)", "Siren", "Emergency vehicle"], "firetruck": ["Fire engine, fire truck (siren)", "Siren"], "alarm": ["Alarm", "Smoke detector, smoke alarm", "Fire alarm", "Alarm clock", "Car alarm", "Buzzer"],
    "smoke": ["Smoke detector, smoke alarm", "Fire alarm"], "buzzer": ["Buzzer"], "bell": ["Bell", "Church bell", "Jingle bell", "Bicycle bell", "Doorbell", "Chime"],
    "bells": ["Bell", "Church bell", "Jingle bell", "Chime", "Wind chime"], "chimes": ["Chime", "Wind chime"], "doorbell": ["Doorbell", "Ding-dong"],
    "door": ["Door", "Slam", "Knock", "Sliding door", "Doorbell"], "knocking": ["Knock", "Door"], "knock": ["Knock", "Door"], "slamming": ["Slam", "Door"],
    "phone": ["Telephone", "Telephone bell ringing", "Ringtone"], "telephone": ["Telephone", "Telephone bell ringing", "Ringtone"], "ringing": ["Telephone bell ringing", "Ringtone", "Alarm clock", "Bell"],
    "ringtone": ["Ringtone", "Telephone bell ringing"], "dialing": ["Telephone dialing, DTMF"], "clock": ["Clock", "Tick", "Tick-tock", "Alarm clock"], "ticking": ["Tick", "Tick-tock", "Clock"],
    "typing": ["Typing", "Computer keyboard", "Typewriter", "Clickety-clack"], "typewriter": ["Typewriter", "Typing"], "mouse-click": ["Clicking"], "clicking": ["Clicking", "Clickety-clack"],
    "writing": ["Writing"], "printer": ["Printer"], "camera": ["Camera", "Single-lens reflex camera"], "scissors": ["Scissors"], "zipper": ["Zipper (clothing)"],
    "keys": ["Keys jangling"], "coin": ["Coin (dropping)"], "coins": ["Coin (dropping)", "Jingle, tinkle"], "cards": ["Shuffling cards"],
    "kitchen": ["Dishes, pots, and pans", "Cutlery, silverware", "Chopping (food)", "Frying (food)", "Microwave oven", "Blender"], "dishes": ["Dishes, pots, and pans", "Cutlery, silverware"],
    "cooking": ["Frying (food)", "Sizzle", "Boiling", "Chopping (food)"], "frying": ["Frying (food)", "Sizzle"], "sizzling": ["Sizzle", "Frying (food)"], "boiling": ["Boiling"],
    "chopping": ["Chopping (food)", "Chop"], "microwave": ["Microwave oven"], "blender": ["Blender"], "tap": ["Water tap, faucet", "Tap"], "faucet": ["Water tap, faucet"],
    "sink": ["Sink (filling or washing)", "Water tap, faucet"], "shower": ["Water", "Sink (filling or washing)", "Bathtub (filling or washing)"], "bath": ["Bathtub (filling or washing)"],
    "toilet": ["Toilet flush"], "flush": ["Toilet flush"], "hairdryer": ["Hair dryer"], "dryer": ["Hair dryer"], "toothbrush": ["Toothbrush", "Electric toothbrush"],
    "vacuum": ["Vacuum cleaner"], "hoover": ["Vacuum cleaner"], "shaver": ["Electric shaver, electric razor"], "fan": ["Mechanical fan", "Air conditioning"], "aircon": ["Air conditioning"],
    "ac": ["Air conditioning"], "washing": ["Mechanisms", "Sink (filling or washing)"], "sewing": ["Sewing machine"], "register": ["Cash register"],
    "hammer": ["Hammer"], "hammering": ["Hammer"], "drill": ["Drill", "Power tool", "Dental drill, dentist's drill"], "drilling": ["Drill", "Power tool"], "saw": ["Sawing"], "sawing": ["Sawing"],
    "chainsaw": ["Chainsaw"], "jackhammer": ["Jackhammer"], "tools": ["Tools", "Power tool", "Hammer", "Drill"], "lawnmower": ["Lawn mower"], "mower": ["Lawn mower"],
    "construction": ["Jackhammer", "Hammer", "Power tool", "Drill"], "sanding": ["Sanding"], "engine-knock": ["Engine knocking"],
    "gun": ["Gunshot, gunfire", "Machine gun", "Cap gun"], "gunshot": ["Gunshot, gunfire", "Machine gun"], "gunfire": ["Gunshot, gunfire", "Machine gun", "Fusillade"], "shooting": ["Gunshot, gunfire"],
    "explosion": ["Explosion", "Boom", "Eruption"], "bomb": ["Explosion", "Boom"], "fireworks": ["Fireworks", "Firecracker", "Explosion"], "firecracker": ["Firecracker", "Fireworks"],
    "pop": ["Burst, pop"], "popping": ["Burst, pop"], "bang": ["Bang", "Boom"], "boom": ["Boom"],
    "glass": ["Glass", "Shatter", "Chink, clink"], "breaking": ["Breaking", "Smash, crash", "Shatter", "Crack"], "shattering": ["Shatter", "Glass"], "crash": ["Smash, crash", "Breaking"], "smash": ["Smash, crash"],
    "wood": ["Wood", "Chop", "Knock", "Crack"], "clink": ["Chink, clink"], "cheers": ["Chink, clink", "Cheering"], "splash": ["Splash, splatter"], "dripping": ["Drip"], "drip": ["Drip"],
    "pouring": ["Pour", "Fill (with liquid)", "Trickle, dribble"], "bubbles": ["Gurgling", "Boiling"], "bubbling": ["Gurgling", "Boiling"],
    "slap": ["Slap, smack"], "thud": ["Thump, thud", "Thunk"], "thump": ["Thump, thud"], "bounce": ["Bouncing", "Basketball bounce"], "bouncing": ["Bouncing", "Basketball bounce"],
    "scratching": ["Scratch", "Scrape"], "scraping": ["Scrape"], "rubbing": ["Rub"], "crumpling": ["Crumpling, crinkling"], "paper": ["Crumpling, crinkling", "Tearing", "Writing"], "tearing": ["Tearing"],
    "squeak": ["Squeak"], "creak": ["Creak"], "creaking": ["Creak"], "rattle": ["Rattle", "Clatter"], "clatter": ["Clatter"], "rumble": ["Rumble"], "rumbling": ["Rumble"],
    "hiss": ["Hiss"], "hissing": ["Hiss"], "whoosh": ["Whoosh, swoosh, swish"], "swoosh": ["Whoosh, swoosh, swish"], "buzz": ["Buzz"], "buzzing": ["Buzz"], "hum": ["Hum", "Mains hum"],
    "humming-noise": ["Hum", "Mains hum"], "beep": ["Beep, bleep"], "ping": ["Ping"], "ding": ["Ding"], "click": ["Clicking"], "tick": ["Tick"], "echo": ["Echo", "Reverberation"],
    "noise": ["Noise", "White noise", "Static", "Environmental noise"], "static": ["Static", "White noise"], "silence": ["Silence"], "quiet": ["Silence"],
    "television": ["Television"], "tv": ["Television"], "radio": ["Radio"], "video": ["Video game music", "Sound effect"], "game": ["Video game music"],
    "church": ["Church bell", "Organ", "Christian music"], "wedding": ["Wedding music"], "party": ["Crowd", "Dance music", "Music"], "restaurant": ["Hubbub, speech noise, speech babble", "Dishes, pots, and pans", "Cutlery, silverware"],
    "cafe": ["Hubbub, speech noise, speech babble", "Dishes, pots, and pans"], "street": ["Traffic noise, roadway noise", "Outside, urban or manmade"], "city": ["Outside, urban or manmade", "Traffic noise, roadway noise"],
    "nature": ["Outside, rural or natural", "Bird vocalization, bird call, bird song", "Wind", "Stream"], "forest": ["Outside, rural or natural", "Bird vocalization, bird call, bird song", "Rustling leaves"],
    "outdoors": ["Outside, urban or manmade", "Outside, rural or natural"], "indoors": ["Inside, small room", "Inside, large room or hall"], "room": ["Inside, small room"],
    "applaud": ["Applause"], "stomach": ["Stomach rumble"], "gurgling": ["Gurgling"], "sound-effect": ["Sound effect"],
}

_STOP = {"a", "an", "the", "of", "and", "or", "in", "on", "with", "sound", "sounds", "noise-of", "some", "someone", "somebody", "is", "are", "my", "to", "for", "at", "from"}


def stem(w):
    w = w.lower()
    for suf in ("ing", "ers", "er", "ed", "es", "s"):
        if len(w) > len(suf) + 2 and w.endswith(suf):
            w = w[: -len(suf)]
            break
    return w


def tokens(text):
    return [t for t in re.findall(r"[a-z0-9']+", text.lower().replace("-", " ")) if t]


def _class_tokens():
    if "ct" not in _cache:
        _cache["ct"] = [{stem(t) for t in tokens(n)} for n in model.class_names()]
    return _cache["ct"]


_cache = {}


def match(query, limit=8):
    """The sound types a typed description stands for: [(class_index, weight 0..1)], best first. Empty if nothing fits."""
    names = model.class_names()
    index = {n.lower(): i for i, n in enumerate(names)}
    words = [t for t in tokens(query) if t not in _STOP]
    if not words:
        return []
    found = {}

    def add(i, w):
        found[i] = max(found.get(i, 0.0), w)
    lowered = query.lower().strip()
    for i, n in enumerate(names):                                      # the exact name of a sound type
        if lowered == n.lower() or lowered in [p.strip().lower() for p in n.split(",")]:
            add(i, 1.0)
    syn_hit = 0
    for w in words:
        key = w if w in SYNONYMS else (stem(w) if stem(w) in SYNONYMS else next((k for k in difflib.get_close_matches(w, SYNONYMS, 1, 0.8)), None) if len(w) >= 5 else None)
        if key:
            syn_hit += 1
            for rank, n in enumerate(SYNONYMS[key]):
                add(index[n.lower()], 1.0 if rank < 3 else 0.85)
    stems = [stem(w) for w in words]
    for i, ct in enumerate(_class_tokens()):                           # words inside the sound type's name
        hits = 0.0
        for s in stems:
            if s in ct:
                hits += 1
            elif len(s) >= 5 and any(len(c) >= 5 and difflib.SequenceMatcher(None, s, c).ratio() >= 0.84 for c in ct):
                hits += 0.8
        if hits:
            add(i, 0.9 * hits / len(stems) if len(stems) > 1 else 0.9)
    best = sorted(found.items(), key=lambda kv: -kv[1])
    return [(i, round(w, 3)) for i, w in best if w >= 0.5][:limit]


def suggestions(prefix, limit=12):
    """Sound type names that start with / contain what is being typed (for the list under the search box)."""
    p = prefix.lower().strip()
    names = model.class_names()
    out = [n for n in names if n.lower().startswith(p)] + [n for n in names if p in n.lower() and not n.lower().startswith(p)]
    return out[:limit]
