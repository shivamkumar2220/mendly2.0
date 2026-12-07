"""
Builds ml/data/synthetic_complaints_2000.csv: 2000 English campus complaints (500 per category),
each with the category and a staff-style solution.

    python ml/make_synthetic_dataset.py

SYNTHETIC DATA. Every row is generated from the hand-written issues below (symptom phrasings +
fixes) combined with campus places, times and impact sentences. It is not real student data.
Use it for demos, the "Fixed before" search and experiments. Because rows built from the same
issue share wording, do not report accuracy measured on this file as real-world accuracy.

Columns: text, category, issue, solution
  text      complaint as a student would write it
  category  IT | Classroom | Maintenance | Lab Equipment  (same labels as the other data files)
  issue     short id of the underlying problem (useful to split train/test by issue)
  solution  what staff did to fix it
"""
import csv
import random
from pathlib import Path

OUT = Path(__file__).resolve().parent / "data" / "synthetic_complaints_2000.csv"
PER_CATEGORY = 500
SEED = 42

PLACES = {
    "general": ["in the library", "in Block A", "in Block B", "in Block C", "in the admin block",
                "in the main academic block", "on the 2nd floor of Block D", "in the seminar hall",
                "in the auditorium", "near the cafeteria", "in the student activity centre",
                "in the faculty block", "on the ground floor of Block E", "in the placement cell"],
    "hostel": ["in Boys Hostel 1", "in Boys Hostel 3", "in Girls Hostel 2", "in hostel block H4",
               "in my hostel room", "in the hostel common room", "in the hostel mess"],
    "room": ["in room 101", "in room 204", "in classroom 3B", "in lecture hall LH-2", "in LT-5",
             "in room 312", "in tutorial room T7", "in the smart classroom on the 1st floor"],
    "lab": ["in the chemistry lab", "in the physics lab", "in the biotech lab", "in the electronics lab",
            "in the mechanical workshop", "in the microbiology lab", "in the civil engineering lab",
            "in the pharmacy lab", "in the electrical machines lab"],
    "complab": ["in computer lab 1", "in computer lab 4", "in the CSE lab", "in the programming lab",
                "in the AI/ML lab", "in the language lab"],
}

TIMES = ["since this morning", "since yesterday", "for the last two days", "for a week now",
         "since Monday", "for the past hour", "again today", "every evening", "after the power cut",
         "since the weekend", "during every lecture", "for three days"]

IMPACTS = {
    "IT": ["Many students are affected.", "I can't submit my assignment.", "We have an online test today.",
           "Everyone on the floor has the same problem.", "Please fix it soon.",
           "It is affecting our project work.", "I have already restarted my laptop."],
    "Classroom": ["The lecture had to be delayed.", "Students at the back can't see or hear.",
                  "Our professor had to cancel the presentation.", "Please fix before tomorrow's class.",
                  "It happens in every lecture.", "Around 60 students use this room."],
    "Maintenance": ["It is very uncomfortable.", "Please send someone soon.", "This is a safety risk.",
                    "Students on the whole floor are affected.", "It has been reported before.",
                    "It smells really bad.", "It is getting worse."],
    "Lab Equipment": ["Our practical is scheduled tomorrow.", "We could not finish the experiment.",
                      "This could be dangerous.", "The whole batch is waiting.",
                      "The lab assistant has been informed.", "Readings are coming out wrong."],
}

# category -> list of (issue id, place groups, symptom phrasings, solutions)
ISSUES = {
    "IT": [
        ("wifi_drops", ["general", "hostel"], [
            "Wi-Fi keeps disconnecting", "the wifi drops every few minutes", "campus wifi disconnects again and again",
            "internet connection keeps dropping", "Wi-Fi signal goes off frequently"],
         ["Access point was rebooting due to a faulty PoE port; moved it to a working switch port.",
          "Replaced the overloaded access point and added a second one for the area."]),
        ("wifi_no_ip", ["general", "hostel"], [
            "Wi-Fi says connected but no internet", "connected to wifi but pages don't load",
            "phone shows connected, no internet", "laptop gets no IP address on the campus wifi"],
         ["DHCP pool for the VLAN was full; expanded the pool and shortened the lease time.",
          "Cleared stale DHCP leases and restarted the DHCP service for that block."]),
        ("wifi_slow", ["general", "hostel"], [
            "internet is extremely slow", "wifi speed is very low", "websites take forever to load on the wifi",
            "videos keep buffering on campus wifi", "the network is painfully slow"],
         ["Added bandwidth limits per user and moved the area to a less crowded channel.",
          "Uplink cable to the floor switch was faulty and running at 100 Mbps; replaced it."]),
        ("wifi_not_visible", ["general", "hostel"], [
            "the campus wifi network is not showing up", "can't find the university wifi network",
            "wifi SSID is not visible", "no wifi network available"],
         ["Access point had lost power; reset the breaker and confirmed the SSID is broadcasting.",
          "Access point firmware had crashed; rebooted it from the controller and updated firmware."]),
        ("wifi_login_page", ["general", "hostel"], [
            "the wifi login page does not open", "captive portal is not loading",
            "wifi asks for login but the page never appears", "can't reach the wifi sign-in page"],
         ["Captive portal server had run out of disk space; cleared logs and restarted the service.",
          "Certificate on the captive portal had expired; renewed it."]),
        ("lan_dead", ["complab", "general"], [
            "the LAN port is not working", "ethernet cable shows network unplugged",
            "wired internet is not working on my desk", "no internet on the LAN connection"],
         ["Wall port was not patched in the rack; patched it to the switch and tested.",
          "Replaced the damaged patch cable and re-terminated the wall jack."]),
        ("lab_pc_no_boot", ["complab"], [
            "the computer does not turn on", "PC won't start", "system is not booting",
            "computer shows a black screen", "PC keeps restarting on its own"],
         ["Reseated the RAM and cleaned the contacts; system boots normally.",
          "Replaced the failed SMPS power supply."]),
        ("lab_pc_slow", ["complab"], [
            "the computers are very slow", "lab PCs take ten minutes to log in",
            "the system hangs again and again", "computers freeze during practicals"],
         ["Disabled background updates during lab hours and cleaned up the disk.",
          "Upgraded the RAM and replaced the failing hard disk with an SSD."]),
        ("lab_virus", ["complab"], [
            "the computers have a virus", "pop-ups keep appearing on the lab PCs",
            "pen drive shows shortcut files after using the lab PC", "antivirus is showing threats"],
         ["Ran a full antivirus scan, removed the malware and re-imaged the affected PCs.",
          "Re-imaged the lab and blocked USB autorun."]),
        ("software_missing", ["complab"], [
            "the software we need is not installed", "Python is not installed on the lab PCs",
            "MATLAB is missing from the lab computers", "Visual Studio Code is not available",
            "the required IDE is not installed"],
         ["Installed the software on the lab image and pushed it to all PCs.",
          "Deployed the software to the lab through the management server."]),
        ("software_licence", ["complab"], [
            "MATLAB shows licence error", "AutoCAD says licence expired",
            "MS Office asks for activation", "software says no licence available"],
         ["Licence server was unreachable after a firewall change; reopened the port.",
          "Renewed the expired licence and reactivated the lab PCs."]),
        ("erp_login", ["general", "hostel"], [
            "I can't log in to the ERP portal", "student portal says invalid password",
            "my ERP account is locked", "can't access the student portal", "the LMS login is not working"],
         ["Account was locked after failed attempts; unlocked it and the student reset the password.",
          "SSO server time was out of sync; corrected NTP and logins work again."]),
        ("email_issue", ["general", "hostel"], [
            "university email is not syncing on my phone", "I am not receiving university emails",
            "Outlook keeps asking for my password", "can't send email from my college account"],
         ["Removed and re-added the account with modern authentication.",
          "Mailbox was full; archived old mail and increased the quota."]),
        ("printer_jam", ["general", "complab"], [
            "the printer is jammed", "printer shows paper jam", "print jobs are stuck in the queue",
            "the printer is not printing", "printer shows offline"],
         ["Cleared the paper jam and replaced the worn pickup roller.",
          "Cleared the stuck print queue and restarted the print spooler."]),
        ("printer_toner", ["general", "complab"], [
            "printouts are faded", "the printer is out of toner", "prints have black lines",
            "pages come out blank from the printer"],
         ["Replaced the toner cartridge.", "Cleaned the drum unit and replaced the toner."]),
        ("biometric", ["general", "hostel"], [
            "the biometric attendance machine is not working", "fingerprint scanner is not recognising us",
            "attendance machine shows network error", "face attendance device is not responding"],
         ["Device had lost network; replaced the LAN cable and resynced attendance data.",
          "Cleaned the sensor and re-enrolled the fingerprints that failed."]),
        ("cctv", ["general", "hostel"], [
            "the CCTV camera is not working", "CCTV screen shows no signal",
            "security camera is offline"],
         ["Replaced the faulty camera power adapter.", "Reconnected the camera to the NVR and restored recording."]),
        ("vpn", ["general"], [
            "VPN is not connecting from home", "can't access the library e-resources from outside campus",
            "remote access to the journals is not working"],
         ["Renewed the expired VPN certificate.", "Fixed the proxy configuration for e-resources."]),
    ],
    "Classroom": [
        ("projector_no_signal", ["room"], [
            "the projector shows no signal", "projector is not detecting the laptop",
            "the projector says no input", "screen is blank when we connect the laptop"],
         ["Replaced the faulty HDMI cable.", "Set the projector to the correct input and reset the HDMI switcher."]),
        ("projector_dim", ["room"], [
            "the projector is very dim", "projector image is blurry", "projector colours look wrong",
            "the projector display is yellowish"],
         ["Replaced the projector lamp.", "Cleaned the lens and filter and adjusted focus."]),
        ("projector_off", ["room"], [
            "the projector turns off during class", "projector shuts down after a few minutes",
            "projector is overheating", "the projector won't switch on"],
         ["Cleaned the clogged air filter; projector no longer overheats.", "Replaced the projector power board."]),
        ("projector_remote", ["room"], [
            "the projector remote is missing", "projector remote is not working"],
         ["Provided a new remote and batteries.", "Replaced the remote batteries."]),
        ("mic_issue", ["room", "general"], [
            "the microphone is not working", "mic makes a loud whistling noise",
            "the cordless mic keeps cutting off", "the sound system is not working"],
         ["Replaced the microphone batteries and re-paired the receiver.",
          "Lowered the gain and repositioned the speakers to stop feedback."]),
        ("speaker_issue", ["room"], [
            "the speakers are not working", "no sound from the classroom computer",
            "audio is very low in the class", "the speakers are crackling"],
         ["Selected the correct audio output and turned on the amplifier.", "Replaced the damaged speaker cable."]),
        ("smartboard", ["room"], [
            "the smart board touch is not working", "smart board is not responding",
            "the interactive panel is frozen", "smart board pen is not writing"],
         ["Recalibrated the touch panel and updated its driver.", "Restarted the panel and replaced the pen battery."]),
        ("class_pc", ["room"], [
            "the classroom computer is not starting", "teacher's PC is not working",
            "the podium computer is very slow"],
         ["Replaced the faulty power cable.", "Cleaned up startup programs and updated the system."]),
        ("whiteboard", ["room"], [
            "the whiteboard is stained and can't be cleaned", "no markers in the classroom",
            "the board is damaged", "whiteboard has come loose from the wall"],
         ["Deep-cleaned the whiteboard and provided new markers.", "Re-mounted the board securely."]),
        ("chairs_broken", ["room"], [
            "several chairs are broken", "the benches are damaged", "desk has a broken leg",
            "chair arm is broken", "not enough chairs"],
         ["Repaired the broken chairs and replaced two that could not be fixed.",
          "Moved extra chairs from the store room."]),
        ("class_light", ["room"], [
            "tube lights are not working", "the lights in the class are flickering",
            "half the lights are off", "the classroom is too dark"],
         ["Replaced the faulty tube lights with LED panels.", "Replaced the flickering light's driver."]),
        ("class_fan", ["room"], [
            "the fan is not working", "ceiling fan is making noise", "fans are very slow",
            "the fan is wobbling dangerously"],
         ["Replaced the fan capacitor.", "Tightened the fan mounting and balanced the blades."]),
        ("class_ac", ["room"], [
            "the AC is not cooling", "the air conditioner is leaking water", "AC is not switching on",
            "the AC remote is missing"],
         ["Cleaned the AC filter and refilled the gas.", "Cleared the blocked drain pipe."]),
        ("curtains", ["room"], [
            "the curtains are torn and sunlight falls on the screen", "window blinds are broken",
            "no curtains so we can't see the projector"],
         ["Replaced the blinds.", "Installed blackout curtains."]),
        ("class_door", ["room"], [
            "the classroom door doesn't lock", "door handle is broken", "the door is jammed"],
         ["Replaced the lock.", "Fixed the door hinge and handle."]),
    ],
    "Maintenance": [
        ("water_leak", ["general", "hostel"], [
            "water is leaking from the ceiling", "there is a leak near the stairs",
            "water is dripping from the roof", "a pipe is leaking"],
         ["Sealed the leaking pipe joint and repaired the damaged ceiling.",
          "Waterproofed the roof section above the leak."]),
        ("tap_leak", ["general", "hostel"], [
            "the tap is leaking in the washroom", "tap won't stop running", "the tap is broken"],
         ["Replaced the tap washer.", "Replaced the broken tap."]),
        ("toilet_block", ["general", "hostel"], [
            "the toilet is blocked", "the washroom is flooded", "flush is not working",
            "the drain is clogged"],
         ["Cleared the blockage and repaired the flush tank.", "Unclogged the drain line with a jet machine."]),
        ("no_water", ["hostel", "general"], [
            "there is no water supply", "no water in the washrooms", "water pressure is very low"],
         ["Restarted the water pump after a tripped motor.", "Cleaned the blocked inlet valve and refilled the tank."]),
        ("hot_water", ["hostel"], [
            "no hot water in the showers", "the geyser is not working", "water heater is broken"],
         ["Replaced the geyser thermostat.", "Replaced the heating element of the geyser."]),
        ("ro_cooler", ["general", "hostel"], [
            "the water cooler is not working", "RO water tastes bad", "the water cooler gives an electric shock",
            "water purifier is leaking", "drinking water is not cold"],
         ["Replaced the RO filters and sanitised the tank.", "Fixed the earthing fault and tested the cooler."]),
        ("power_cut", ["general", "hostel"], [
            "there is no electricity", "power is cut in the whole floor", "the MCB keeps tripping",
            "no power since the storm"],
         ["Replaced the faulty MCB in the distribution board.", "Repaired the damaged cable feeding the floor."]),
        ("socket", ["general", "hostel"], [
            "the power socket is not working", "socket is sparking", "the plug point is burnt",
            "charging point is loose"],
         ["Replaced the burnt socket and checked the wiring.", "Tightened the loose connections and replaced the socket."]),
        ("lights", ["general", "hostel"], [
            "the corridor lights are not working", "the stairs are dark at night",
            "street lights are off near the hostel", "lights are flickering"],
         ["Replaced the faulty lights.", "Repaired the timer switch for the corridor lights."]),
        ("hostel_fan", ["hostel"], [
            "the fan in my room is not working", "room fan is very slow", "the fan regulator is broken"],
         ["Replaced the fan capacitor.", "Replaced the regulator."]),
        ("hostel_ac", ["hostel", "general"], [
            "the AC is not cooling", "air conditioner is making loud noise", "the AC is leaking water"],
         ["Cleaned the filter and refilled the gas.", "Fixed the loose fan in the outdoor unit."]),
        ("lift", ["general", "hostel"], [
            "the lift is not working", "the lift is stuck between floors", "lift door does not close",
            "the elevator is making strange noises", "someone is stuck in the lift"],
         ["Lift contractor reset the controller and fixed the door sensor.",
          "Replaced the worn door roller; lift tested and back in service."]),
        ("cleaning", ["general", "hostel"], [
            "the washroom is very dirty", "garbage has not been collected", "dustbins are overflowing",
            "the corridor has not been cleaned", "classroom is dirty"],
         ["Housekeeping cleaned the area and the cleaning schedule was increased.",
          "Garbage was cleared and an extra pickup was added."]),
        ("pests", ["hostel", "general"], [
            "there are cockroaches in the room", "rats are seen in the mess", "lots of mosquitoes",
            "bed bugs in the hostel room", "termites in the cupboard"],
         ["Pest control treatment done for the whole floor.", "Fogging done and drains covered."]),
        ("door_lock", ["hostel", "general"], [
            "my room door lock is broken", "the window glass is broken", "cupboard lock is not working",
            "the main door doesn't close"],
         ["Replaced the lock.", "Replaced the broken glass pane."]),
        ("furniture_hostel", ["hostel"], [
            "the bed is broken", "the study table is damaged", "the mattress is torn", "the chair is broken"],
         ["Repaired the bed frame.", "Replaced the damaged furniture."]),
        ("seepage", ["general", "hostel"], [
            "there is seepage on the wall", "the wall has dampness and fungus", "paint is peeling due to moisture"],
         ["Fixed the leaking pipe behind the wall and repainted.", "Applied waterproof coating."]),
        ("mess_hygiene", ["hostel"], [
            "the mess kitchen is unhygienic", "flies in the dining area", "the mess water cooler is dirty"],
         ["Deep-cleaned the kitchen and installed fly screens.", "Cleaned and sanitised the cooler."]),
    ],
    "Lab Equipment": [
        ("microscope", ["lab"], [
            "the microscope light is not working", "microscope image is blurry",
            "the microscope focus knob is stuck", "microscope lens is damaged"],
         ["Replaced the microscope bulb.", "Cleaned the lenses and lubricated the focus mechanism."]),
        ("centrifuge", ["lab"], [
            "the centrifuge is vibrating a lot", "centrifuge is not starting", "the centrifuge lid won't open",
            "centrifuge makes grinding noise"],
         ["Rebalanced the rotor and replaced the worn bearing.", "Replaced the lid lock sensor."]),
        ("fume_hood", ["lab"], [
            "the fume hood alarm is beeping", "the fume hood is not sucking air", "fume hood fan is not working"],
         ["Replaced the fume hood exhaust fan belt.", "Recalibrated the airflow sensor."]),
        ("gas_leak", ["lab"], [
            "there is a gas smell in the lab", "the Bunsen burner gas line is leaking",
            "gas tap is not closing properly"],
         ["Shut off the supply, replaced the leaking gas tap and leak-tested the line.",
          "Replaced the cracked rubber tubing."]),
        ("balance", ["lab"], [
            "the weighing balance shows wrong readings", "the electronic balance is not calibrated",
            "the balance display is not working"],
         ["Calibrated the balance with standard weights.", "Replaced the balance adapter."]),
        ("oscilloscope", ["lab"], [
            "the oscilloscope shows no waveform", "oscilloscope probes are broken",
            "the CRO is not working", "the function generator is not working"],
         ["Replaced the damaged probes.", "Repaired the oscilloscope input channel."]),
        ("multimeter", ["lab"], [
            "the multimeters are giving wrong readings", "multimeter battery is dead", "multimeter fuse has blown"],
         ["Replaced the batteries.", "Replaced the blown fuse."]),
        ("incubator", ["lab"], [
            "the incubator temperature is wrong", "incubator is not heating", "the incubator alarm is ringing"],
         ["Replaced the temperature controller.", "Recalibrated the thermostat."]),
        ("autoclave", ["lab"], [
            "the autoclave is not building pressure", "autoclave is leaking steam", "the autoclave is not starting"],
         ["Replaced the door gasket.", "Repaired the heating element and tested the safety valve."]),
        ("spectro", ["lab"], [
            "the spectrophotometer is giving wrong values", "spectrophotometer lamp is not working"],
         ["Replaced the lamp and recalibrated.", "Cleaned the cuvette holder and recalibrated."]),
        ("lathe", ["lab"], [
            "the lathe machine is not working", "the lathe emergency stop is stuck",
            "drilling machine is making noise", "the welding machine is not working"],
         ["Replaced the worn belt and checked the emergency stop.", "Repaired the motor wiring."]),
        ("eyewash", ["lab"], [
            "the eye wash station is not working", "the safety shower is not working",
            "the fire extinguisher in the lab is expired"],
         ["Repaired the eye wash valve and flushed the line.", "Replaced the expired extinguisher."]),
        ("ph_meter", ["lab"], [
            "the pH meter is giving wrong readings", "pH electrode is broken"],
         ["Replaced the electrode and calibrated with buffers.", "Recalibrated the pH meter."]),
        ("hot_plate", ["lab"], [
            "the hot plate is not heating", "magnetic stirrer is not working", "the water bath is not heating"],
         ["Replaced the heating element.", "Replaced the stirrer motor."]),
        ("lab_power", ["lab"], [
            "the bench power supply is not working", "sockets on the lab bench are dead",
            "the DC power supply shows wrong voltage"],
         ["Replaced the bench fuse.", "Repaired the power supply regulator."]),
    ],
}


def complaint(rng, symptom, places, category):
    place = rng.choice(PLACES[rng.choice(places)])
    when = rng.choice(TIMES)
    impact = rng.choice(IMPACTS[category])
    s = symptom[0].upper() + symptom[1:]
    templates = [
        f"{s} {place}",
        f"{s} {place} {when}",
        f"{s} {place}. {impact}",
        f"{s} {place} {when}. {impact}",
        f"{place[0].upper() + place[1:]}, {symptom}",
        f"{place[0].upper() + place[1:]}, {symptom} {when}",
        f"Hi, {symptom} {place}. {impact}",
        f"Please help, {symptom} {place}",
        f"{s}. {impact}",
    ]
    return rng.choice(templates)


def build():
    rng = random.Random(SEED)
    rows = []
    for category, issues in ISSUES.items():
        seen = set()
        attempts = 0
        while len(seen) < PER_CATEGORY:
            attempts += 1
            if attempts > PER_CATEGORY * 200:
                raise RuntimeError(f"Not enough variety to make {PER_CATEGORY} unique rows for {category}")
            issue, places, symptoms, fixes = issues[len(seen) % len(issues)] if attempts <= PER_CATEGORY \
                else rng.choice(issues)
            text = complaint(rng, rng.choice(symptoms), places, category)
            if text.lower() in seen:
                continue
            seen.add(text.lower())
            rows.append({"text": text, "category": category, "issue": issue, "solution": rng.choice(fixes)})
    rng.shuffle(rows)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    with open(OUT, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=["text", "category", "issue", "solution"])
        writer.writeheader()
        writer.writerows(rows)
    return rows


if __name__ == "__main__":
    rows = build()
    print(f"Wrote {len(rows)} rows to {OUT}")
