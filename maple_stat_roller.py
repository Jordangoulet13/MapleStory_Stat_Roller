#!/usr/bin/env python3
"""
MapleStory Stat Roller
Automatically clicks the GENERATE button until STR=4 and DEX=4
"""

import pyautogui
import pytesseract
from PIL import Image
import time
import re
import tkinter as tk
import subprocess
import cv2
import numpy as np
from pynput import keyboard
import warnings
warnings.filterwarnings('ignore')
import easyocr

# Initialize EasyOCR reader (only once, globally)
easy_reader = None

# Configuration
DICE_BUTTON_COORDS = None  # Will be set by user
STR_REGION = None  # (x, y, width, height)
DEX_REGION = None  # (x, y, width, height)
INT_REGION = None  # (x, y, width, height)
LUK_REGION = None  # (x, y, width, height)
SCREEN_SCALE_X = None  # Display scaling factor
SCREEN_SCALE_Y = None  # Display scaling factor

TARGET_STAT_1 = None
TARGET_STAT_2 = None
STAT_1_NAME = None
STAT_2_NAME = None
CLICK_DELAY = 0.5  # Delay between clicks in seconds

# Global flag for ESC key
stop_script = False

def on_press(key):
    """Handle ESC key press to stop script"""
    global stop_script
    if key == keyboard.Key.esc:
        focus_terminal()
        print("\n\n🛑 ESC pressed - stopping script...")
        stop_script = True
        return False  # Stop listener


class RegionSelector:
    """Visual region selector using transparent overlay"""
    def __init__(self):
        self.root = tk.Tk()
        self.root.attributes('-alpha', 0.3)
        self.root.attributes('-topmost', True)
        self.root.configure(bg='red')

        # Make it fullscreen but transparent
        screen_width = self.root.winfo_screenwidth()
        screen_height = self.root.winfo_screenheight()
        self.root.geometry(f"{screen_width}x{screen_height}+0+0")

        self.canvas = tk.Canvas(self.root, highlightthickness=0, bg='black')
        self.canvas.pack(fill='both', expand=True)

        self.start_x = None
        self.start_y = None
        self.rect = None
        self.region = None

        self.canvas.bind('<Button-1>', self.on_press)
        self.canvas.bind('<B1-Motion>', self.on_drag)
        self.canvas.bind('<ButtonRelease-1>', self.on_release)

    def on_press(self, event):
        self.start_x = event.x
        self.start_y = event.y
        if self.rect:
            self.canvas.delete(self.rect)
        self.rect = self.canvas.create_rectangle(
            self.start_x, self.start_y, self.start_x, self.start_y,
            outline='red', width=3
        )

    def on_drag(self, event):
        if self.rect:
            self.canvas.coords(self.rect, self.start_x, self.start_y, event.x, event.y)

    def on_release(self, event):
        x1 = min(self.start_x, event.x)
        y1 = min(self.start_y, event.y)
        x2 = max(self.start_x, event.x)
        y2 = max(self.start_y, event.y)
        self.region = (x1, y1, x2 - x1, y2 - y1)
        self.root.quit()

    def select(self):
        self.root.mainloop()
        self.root.destroy()
        return self.region


def find_stat_numbers_in_panel(panel_img):
    """Find STR, DEX, INT, and LUK number regions within the panel image"""
    # Looking at stat_panel.png, the numbers are positioned after the labels
    width, height = panel_img.size

    # Make regions even bigger and ensure full capture
    num_width = int(width * 0.18)  # Even wider
    num_height = int(height * 0.16)  # Even taller

    # Positions for each stat
    str_x = int(width * 0.28)
    str_y = int(height * 0.15)

    dex_x = int(width * 0.28)
    dex_y = int(height * 0.33)

    int_x = int(width * 0.28)
    int_y = int(height * 0.51)

    luk_x = int(width * 0.28)
    luk_y = int(height * 0.67)

    str_region = (str_x, str_y, num_width, num_height)
    dex_region = (dex_x, dex_y, num_width, num_height)
    int_region = (int_x, int_y, num_width, num_height)
    luk_region = (luk_x, luk_y, num_width, num_height)

    return str_region, dex_region, int_region, luk_region


def find_generate_button(panel_img):
    """Find the GENERATE button position"""
    width, height = panel_img.size
    # GENERATE button is in the top-right area of the panel
    # Need to click more to the left to center on the button
    button_x = int(width * 0.62)  # More to the left
    button_y = int(height * 0.20)  # Slightly higher

    return button_x, button_y


def setup_coordinates():
    """Fully automatic setup - finds the stat panel on screen"""
    global SCREEN_SCALE_X, SCREEN_SCALE_Y

    print("=== MapleStory Stat Roller Setup ===\n")

    print("Make sure the MapleStory Worlds stat panel is visible on screen...")
    print("Press Enter when ready...")
    input()

    # Load the template panel image
    try:
        panel_img = Image.open("stat_panel.png")
        print(f"Loaded stat_panel.png ({panel_img.width}x{panel_img.height})\n")
    except FileNotFoundError:
        print("ERROR: stat_panel.png not found!")
        print("Please create a screenshot of the stat panel and save it as 'stat_panel.png'")
        print("Use Cmd+Shift+4 to screenshot just the beige stat panel box.")
        exit(1)

    # Focus game and take screenshot
    print("Searching for stat panel on screen...")
    focus_maplestory()
    time.sleep(0.5)
    screenshot = pyautogui.screenshot()

    # Detect display scaling (Retina displays)
    logical_width, logical_height = pyautogui.size()
    screenshot_width, screenshot_height = screenshot.size
    scale_x = screenshot_width / logical_width
    scale_y = screenshot_height / logical_height

    # Store scaling factors globally
    SCREEN_SCALE_X = scale_x
    SCREEN_SCALE_Y = scale_y

    print(f"Display scaling detected: {scale_x}x (screenshot: {screenshot_width}x{screenshot_height}, logical: {logical_width}x{logical_height})\n")

    # Convert to cv2 format and search for the panel
    screenshot_cv = cv2.cvtColor(np.array(screenshot), cv2.COLOR_RGB2BGR)
    panel_cv = cv2.cvtColor(np.array(panel_img), cv2.COLOR_RGB2BGR)

    result = cv2.matchTemplate(screenshot_cv, panel_cv, cv2.TM_CCOEFF_NORMED)
    min_val, max_val, min_loc, max_loc = cv2.minMaxLoc(result)

    if max_val > 0.8:
        panel_x_screenshot, panel_y_screenshot = max_loc
        # Convert screenshot coordinates to logical coordinates
        panel_x = int(panel_x_screenshot / scale_x)
        panel_y = int(panel_y_screenshot / scale_y)
        print(f"✓ Found panel at screen position: ({panel_x}, {panel_y}) [confidence: {max_val:.2f}]\n")
    else:
        print(f"✗ Auto-detection failed (confidence: {max_val:.2f})")
        print("Make sure the stat panel is fully visible and matches stat_panel.png")
        exit(1)

    # Auto-detect stat number regions within the panel
    # These are in screenshot coordinates (from the high-res panel image)
    str_region_rel, dex_region_rel, int_region_rel, luk_region_rel = find_stat_numbers_in_panel(panel_img)

    print(f"✓ Auto-detected STR region: {str_region_rel}")
    print(f"✓ Auto-detected DEX region: {dex_region_rel}")
    print(f"✓ Auto-detected INT region: {int_region_rel}")
    print(f"✓ Auto-detected LUK region: {luk_region_rel}\n")

    # Auto-detect GENERATE button (in screenshot coords)
    button_x_rel, button_y_rel = find_generate_button(panel_img)
    # Scale button coords to logical coords for clicking
    button_x_rel_scaled = int(button_x_rel / scale_x)
    button_y_rel_scaled = int(button_y_rel / scale_y)
    dice_button = (panel_x + button_x_rel_scaled, panel_y + button_y_rel_scaled)
    print(f"✓ Auto-detected GENERATE button: {dice_button}\n")


    # Convert relative regions to absolute screen coordinates (keep in screenshot coords for OCR)
    str_region = (
        panel_x_screenshot + str_region_rel[0],
        panel_y_screenshot + str_region_rel[1],
        str_region_rel[2],
        str_region_rel[3]
    )

    dex_region = (
        panel_x_screenshot + dex_region_rel[0],
        panel_y_screenshot + dex_region_rel[1],
        dex_region_rel[2],
        dex_region_rel[3]
    )

    int_region = (
        panel_x_screenshot + int_region_rel[0],
        panel_y_screenshot + int_region_rel[1],
        int_region_rel[2],
        int_region_rel[3]
    )

    luk_region = (
        panel_x_screenshot + luk_region_rel[0],
        panel_y_screenshot + luk_region_rel[1],
        luk_region_rel[2],
        luk_region_rel[3]
    )

    print(f"Setup complete!")
    print(f"  GENERATE button: {dice_button}")
    print(f"  STR region: {str_region}")
    print(f"  DEX region: {dex_region}")
    print(f"  INT region: {int_region}")
    print(f"  LUK region: {luk_region}\n")

    return dice_button, str_region, dex_region, int_region, luk_region


def extract_number(screenshot, region, debug_name="", attempt=0):
    """Extract number from a region of the screenshot using OCR"""
    cropped = screenshot.crop((
        region[0],
        region[1],
        region[0] + region[2],
        region[1] + region[3]
    ))

    # Save for debugging
    cropped.save(f"debug_attempt{attempt}_{debug_name}.png")

    # Try preprocessing for better OCR
    # Convert to grayscale
    cropped = cropped.convert('L')

    # Apply binary threshold - convert to pure black and white
    import numpy as np
    img_array = np.array(cropped)

    # Better threshold - darker text
    threshold = 140  # Higher = more aggressive
    img_array = np.where(img_array < threshold, 0, 255).astype(np.uint8)
    cropped = Image.fromarray(img_array)

    # Scale up 5x for better OCR
    cropped = cropped.resize((cropped.width * 5, cropped.height * 5), Image.NEAREST)

    # Save processed version
    cropped.save(f"debug_attempt{attempt}_{debug_name}_processed.png")

    # Use pytesseract to extract text - try different PSM modes
    debug_results = []
    # Try more PSM modes and different configs
    psm_configs = [
        (7, '--psm 7 -c tesseract_char_whitelist=0123456789'),
        (10, '--psm 10 -c tesseract_char_whitelist=0123456789'),
        (8, '--psm 8 -c tesseract_char_whitelist=0123456789'),
        (6, '--psm 6 -c tesseract_char_whitelist=0123456789'),
        (13, '--psm 13 -c tesseract_char_whitelist=0123456789'),
        (7, '--psm 7 --oem 1 -c tesseract_char_whitelist=0123456789'),  # Try LSTM mode
    ]

    for psm, config in psm_configs:
        text = pytesseract.image_to_string(cropped, config=config).strip()

        debug_results.append(f"PSM{psm}:'{text}'")

        # Extract all numbers found
        numbers = re.findall(r'\d+', text)
        if numbers:
            # Return first number found (trust OCR)
            num = int(numbers[0])
            # Only reject obviously wrong values (like 0, 1, 2, 3, or > 13)
            if 4 <= num <= 13:
                return num
            # If we got an invalid number, try next PSM mode

    # If tesseract failed, try EasyOCR as fallback
    global easy_reader
    if easy_reader is None:
        easy_reader = easyocr.Reader(['en'], gpu=False)

    try:
        # EasyOCR expects numpy array
        img_array = np.array(cropped)
        results = easy_reader.readtext(img_array, allowlist='0123456789', detail=0)

        if results:
            text = results[0]
            numbers = re.findall(r'\d+', text)
            if numbers:
                num = int(numbers[0])
                if 4 <= num <= 13:
                    if attempt > 0:
                        print(f"    [EasyOCR rescued {debug_name}] Got: {num}")
                    return num
    except Exception as e:
        pass

    # Debug output when both OCR engines fail
    if attempt > 0:
        print(f"    [OCR FAILED {debug_name}] {' | '.join(debug_results)}")

    return None


def focus_maplestory():
    """Bring MapleStory window to front"""
    script = '''
    tell application "System Events"
        set frontmost of process "MapleStory Worlds" to true
    end tell
    '''
    subprocess.run(['osascript', '-e', script])
    time.sleep(0.2)  # Small delay to ensure window is focused


def focus_terminal():
    """Bring terminal window back to front"""
    # Detect which terminal is running
    script = '''
    tell application "System Events"
        if exists process "iTerm2" then
            set frontmost of process "iTerm2" to true
        else if exists process "Terminal" then
            set frontmost of process "Terminal" to true
        end if
    end tell
    '''
    subprocess.run(['osascript', '-e', script])


def check_stats(str_region, dex_region, int_region, luk_region, attempt=0):
    """Capture screen and check current STR, DEX, INT, and LUK values"""
    focus_maplestory()
    screenshot = pyautogui.screenshot()

    str_value = extract_number(screenshot, str_region, "STR", attempt)
    dex_value = extract_number(screenshot, dex_region, "DEX", attempt)
    int_value = extract_number(screenshot, int_region, "INT", attempt)
    luk_value = extract_number(screenshot, luk_region, "LUK", attempt)

    return str_value, dex_value, int_value, luk_value


def select_class():
    """Ask user to select their class and set target stats"""
    global TARGET_STAT_1, TARGET_STAT_2, STAT_1_NAME, STAT_2_NAME

    print("=== MapleStory Stat Roller ===\n")
    print("Select your class:")
    print("1: Warrior (Fighter/Page/Spearman)")
    print("2: Magician (all paths)")
    print("3: Bowman (Hunter/Crossbowman)")
    print("4: Thief (Assassin/Bandit)")
    print()

    while True:
        choice = input("Enter your choice (1-4): ").strip()

        if choice == "1":
            STAT_1_NAME = "INT"
            STAT_2_NAME = "LUK"
            print("Rolling for Warrior: INT=4, LUK=4\n")
            break
        elif choice == "2":
            STAT_1_NAME = "STR"
            STAT_2_NAME = "DEX"
            print("Rolling for Magician: STR=4, DEX=4\n")
            break
        elif choice == "3":
            STAT_1_NAME = "INT"
            STAT_2_NAME = "LUK"
            print("Rolling for Bowman: INT=4, LUK=4\n")
            break
        elif choice == "4":
            STAT_1_NAME = "STR"
            STAT_2_NAME = "INT"
            print("Rolling for Thief: STR=4, INT=4\n")
            break
        else:
            print("Invalid choice. Please enter 1, 2, 3, or 4.\n")

    TARGET_STAT_1 = 4
    TARGET_STAT_2 = 4


def main():
    global DICE_BUTTON_COORDS, STR_REGION, DEX_REGION, INT_REGION, LUK_REGION, stop_script

    # Clean up old debug images
    import glob
    for f in glob.glob("debug_*.png"):
        try:
            import os
            os.remove(f)
        except:
            pass

    # Select class and set target stats
    select_class()

    # Setup coordinates
    DICE_BUTTON_COORDS, STR_REGION, DEX_REGION, INT_REGION, LUK_REGION = setup_coordinates()

    print("Setup complete! Starting in 3 seconds...")
    print(f"Target: {STAT_1_NAME}={TARGET_STAT_1}, {STAT_2_NAME}={TARGET_STAT_2}")
    print("Press ESC key to stop at any time (or move mouse to corner).\n")

    # Start keyboard listener for ESC key
    listener = keyboard.Listener(on_press=on_press)
    listener.start()

    time.sleep(3)

    attempts = 0
    none_count = 0
    total_ocr_failures = 0

    try:
        while True:
            # Check if ESC was pressed
            if stop_script:
                print(f"Stopped after {attempts} attempts.")
                break

            attempts += 1

            # Check for failsafe (mouse in corner)
            try:
                pyautogui.position()  # This will raise FailSafeException if mouse in corner
            except pyautogui.FailSafeException:
                print(f"\n\n🛑 Stopped by failsafe (mouse in corner) after {attempts} attempts.")
                return

            # Check if ESC was pressed before clicking
            if stop_script:
                print(f"Stopped after {attempts} attempts.")
                break

            # Focus the game window before clicking
            focus_maplestory()
            time.sleep(0.2)

            # Click the GENERATE button - move mouse first, then click
            pyautogui.moveTo(DICE_BUTTON_COORDS[0], DICE_BUTTON_COORDS[1], duration=0.1)
            time.sleep(0.1)
            pyautogui.click()

            # Check if ESC was pressed during click
            if stop_script:
                focus_terminal()
                print(f"Stopped after {attempts} attempts.")
                break

            time.sleep(CLICK_DELAY)  # Wait for animation

            # Check current stats
            str_value, dex_value, int_value, luk_value = check_stats(STR_REGION, DEX_REGION, INT_REGION, LUK_REGION, attempts)

            print(f"Attempt {attempts}: STR={str_value}, DEX={dex_value}, INT={int_value}, LUK={luk_value}")

            # Check if OCR is failing - just skip this attempt if any stat is None
            if str_value is None or dex_value is None or int_value is None or luk_value is None:
                none_count += 1
                total_ocr_failures += 1
                if none_count >= 5:  # Increased tolerance
                    print(f"\n❌ ERROR: Failed to read stats 5 times in a row. Check your region selection or debug images.")
                    print(f"Total OCR failures: {total_ocr_failures}/{attempts} attempts ({total_ocr_failures/attempts*100:.1f}%)")
                    break
                # Skip to next attempt without checking target
                continue
            else:
                none_count = 0  # Reset counter if we get valid values

            # Check if we hit the target based on class
            stat_values = {
                "STR": str_value,
                "DEX": dex_value,
                "INT": int_value,
                "LUK": luk_value
            }

            if stat_values.get(STAT_1_NAME) == TARGET_STAT_1 and stat_values.get(STAT_2_NAME) == TARGET_STAT_2:
                focus_terminal()
                print(f"\n🎉 SUCCESS! Found {STAT_1_NAME}={TARGET_STAT_1} and {STAT_2_NAME}={TARGET_STAT_2} after {attempts} attempts!")
                print(f"Final stats: STR={str_value}, DEX={dex_value}, INT={int_value}, LUK={luk_value}")
                print(f"Total OCR failures: {total_ocr_failures}/{attempts} attempts ({total_ocr_failures/attempts*100:.1f}%)")
                break

    except KeyboardInterrupt:
        print(f"\n\nStopped by user after {attempts} attempts.")
        print(f"Total OCR failures: {total_ocr_failures}/{attempts} attempts ({total_ocr_failures/attempts*100:.1f}%)")
    except pyautogui.FailSafeException:
        print(f"\n\n🛑 Stopped by failsafe (mouse in corner) after {attempts} attempts.")
        print(f"Total OCR failures: {total_ocr_failures}/{attempts} attempts ({total_ocr_failures/attempts*100:.1f}%)")
    except Exception as e:
        print(f"\n\nError occurred: {e}")
        print(f"Total OCR failures: {total_ocr_failures}/{attempts} attempts ({total_ocr_failures/attempts*100:.1f}%)")


if __name__ == "__main__":
    # Fail-safe: move mouse to corner to stop
    pyautogui.FAILSAFE = True
    main()
