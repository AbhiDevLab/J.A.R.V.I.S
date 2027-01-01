import os
import re
import sqlite3
import struct
import subprocess
import time
import webbrowser
from playsound import playsound
import eel
import pyaudio
import pyautogui
from engine.command import (
    speak,
    takecommand,
    _route_hotword_activation,
    _should_pause_hotword,
)
from engine.config import ASSISTANT_NAME, PRIMARY_ASSISTANT_NAME
import pvporcupine
from shlex import quote

from engine.helper import extract_yt_term, remove_words


con = sqlite3.connect("jarvis.db")
cursor = con.cursor()
# A clean desktop install has no personal commands or imported contacts.
with con:
    con.execute("CREATE TABLE IF NOT EXISTS sys_command(id INTEGER PRIMARY KEY, name TEXT, path TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS web_command(id INTEGER PRIMARY KEY, name TEXT, url TEXT)")
    con.execute("CREATE TABLE IF NOT EXISTS contacts(id INTEGER PRIMARY KEY, name TEXT, mobile_no TEXT, email TEXT)")

# Playing Assistant Sound Function
@eel.expose
def playAssistantSound():
    music_dir = "www\\assets\\audio\\start_sound.mp3"
    try:
        playsound(music_dir)
    except Exception:
        print("Startup sound unavailable.")

def openCommand(query):
    query = query.replace(PRIMARY_ASSISTANT_NAME, "")
    query = query.replace("open", "")
    query = query.strip().lower()  # Normalize to lowercase

    app_name = query

    if app_name != "":
        try:
            # Case-insensitive search in sys_command
            cursor.execute("SELECT path FROM sys_command WHERE LOWER(name) = LOWER(?)", (app_name,))
            result = cursor.fetchall()

            if len(result) != 0:
                path = result[0][0]
                # announce (speak will update the hood)
                speak("Opening " + app_name)

                if path.startswith("start"):
                    os.system(path)
                else:
                    os.startfile(path)

            else:
                # Case-insensitive search in web_command
                cursor.execute("SELECT url FROM web_command WHERE LOWER(name) = LOWER(?)", (app_name,))
                result = cursor.fetchall()

                if len(result) != 0:
                    speak("Opening " + app_name)
                    webbrowser.open(result[0][0])

                else:
                    speak("Opening " + app_name)
                    try:
                        os.system("start " + app_name + ".exe")
                    except Exception as e:
                        print(f"Error: {e}")
                        speak("Sorry, I am unable to open " + app_name)

        except Exception as e:
            print(f"Error in openCommand: {e}")
            speak("Something went wrong")

def PlayYoutube(query):
    try:
        # Remove trigger phrases
        search_term = query.replace("play", "").replace("on youtube", "").replace("youtube", "").strip()
        
        if not search_term:
            speak("What would you like me to play on YouTube?")
            search_term = takecommand().strip()
            
        if search_term:
            speak(f"Playing {search_term} on YouTube")
            import pywhatkit as kit
            kit.playonyt(search_term)
        else:
            speak("I didn't catch what you want to play on YouTube")
    except Exception as e:
        print(f"Error in PlayYoutube: {e}")
        speak("Sorry, I couldn't play that on YouTube")

#
def hotword(
    interrupt_event=None,
    speaking_event=None,
    mic_busy_event=None,
    continuous_listening_event=None,
    hotword_paused_event=None,
):
    porcupine = None
    paud = None
    audio_stream = None

    try:
        porcupine = pvporcupine.create(
            keywords=["jarvis"],
            sensitivities=[0.9],
        )

        paud = pyaudio.PyAudio()

        while True:

            # ---------------------------------------------------------
            # SpeechRecognition owns the microphone.
            # Release the Porcupine audio stream while it is busy.
            # ---------------------------------------------------------
            continuous_mode = (
                continuous_listening_event is not None
                and continuous_listening_event.is_set()
            )
            mic_busy = (
                mic_busy_event is not None
                and mic_busy_event.is_set()
            )
            speaking = (
                speaking_event is not None
                and speaking_event.is_set()
            )

            # Continuous STT owns the microphone during capture. Between
            # captures, Porcupine stays paused except while TTS is active,
            # allowing a wake-word barge-in without a second recorder.
            if _should_pause_hotword(continuous_mode, mic_busy, speaking):
                if audio_stream is not None:
                    try:
                        audio_stream.stop_stream()
                    except Exception:
                        pass

                    try:
                        audio_stream.close()
                    except Exception:
                        pass

                    audio_stream = None

                if hotword_paused_event is not None:
                    if continuous_mode:
                        hotword_paused_event.set()
                    else:
                        hotword_paused_event.clear()

                time.sleep(0.05)
                continue

            if hotword_paused_event is not None:
                hotword_paused_event.clear()

            # ---------------------------------------------------------
            # Re-open the Porcupine stream when the microphone
            # becomes available again.
            # ---------------------------------------------------------
            if audio_stream is None:
                audio_stream = paud.open(
                    rate=porcupine.sample_rate,
                    channels=1,
                    format=pyaudio.paInt16,
                    input=True,
                    frames_per_buffer=porcupine.frame_length,
                )

            keyword = audio_stream.read(
                porcupine.frame_length,
                exception_on_overflow=False,
            )

            keyword = struct.unpack_from(
                "h" * porcupine.frame_length,
                keyword,
            )

            keyword_index = porcupine.process(keyword)

            if keyword_index >= 0:

                print("hotword detected")

                # -----------------------------------------------------
                # Phase 9.2: a hotword during TTS interrupts playback.
                # In continuous mode a stray wake-word hit outside TTS
                # must never launch a second UI/listening flow.
                # -----------------------------------------------------
                decision = _route_hotword_activation(
                    continuous_mode,
                    speaking,
                    interrupt_event,
                )
                if decision == "interrupted":
                    print("Wake-word barge-in detected; stopping JARVIS speech.")
                    continue
                if decision == "ignored":
                    continue

                # -----------------------------------------------------
                # Normal wake-word activation remains unchanged.
                # -----------------------------------------------------
                import pyautogui as autogui

                autogui.keyDown("win")
                autogui.press("j")

                time.sleep(2)

                autogui.keyUp("win")

    except Exception as e:
        print("Hotword listener stopped:", e)

    finally:

        if porcupine is not None:
            try:
                porcupine.delete()
            except Exception:
                pass

        if audio_stream is not None:
            try:
                audio_stream.stop_stream()
            except Exception:
                pass

            try:
                audio_stream.close()
            except Exception:
                pass

        if paud is not None:
            try:
                paud.terminate()
            except Exception:
                pass

        if hotword_paused_event is not None:
            hotword_paused_event.set()

# Whatsapp Message Sending 
def findContact(query):

    words_to_remove = [ASSISTANT_NAME, 'make', 'a', 'to', 'phone', 'call', 'send', 'message', 'wahtsapp', 'video']
    query = remove_words(query, words_to_remove)

    try:
        query = query.strip().lower()
        cursor.execute("SELECT mobile_no FROM contacts WHERE LOWER(name) LIKE ? OR LOWER(name) LIKE ?", ('%' + query + '%', query + '%'))
        results = cursor.fetchall()
        print(results[0][0])
        mobile_number_str = str(results[0][0])

        if not mobile_number_str.startswith('+91'):
            mobile_number_str = '+91' + mobile_number_str

        return mobile_number_str, query
    except:
        speak('not exist in contacts')
        return 0, 0

def whatsApp(mobile_no, message, flag, name):

    if flag == 'message':
        target_tab = 12
        jarvis_message = "Sir, Message is sent successfully to "+name

    elif flag == 'call':
        target_tab = 7
        message = ''
        jarvis_message = "Calling to "+name

    else:
        target_tab = 6
        message = ''
        jarvis_message = "Starting video call with "+name

    # Encode the message for URL
    encoded_message = quote(message)

    # Construct the URL
    whatsapp_url = f"whatsapp://send?phone={mobile_no}&text={encoded_message}"

    # Construct the full command
    full_command = f'start "" "{whatsapp_url}"'

    # Open WhatsApp with the constructed URL using cmd.exe
    subprocess.run(full_command, shell=True)
    time.sleep(5)
    subprocess.run(full_command, shell=True)

    pyautogui.hotkey('ctrl', 'f')

    for i in range(1, target_tab):
        pyautogui.hotkey('tab')

    pyautogui.hotkey('enter')
    speak(jarvis_message)
    
# Android Automation
def makeCall(name, mobileNo):
    mobileNo = mobileNo.replace(" ", "")
    speak("Calling " + name)
    command = 'adb shell am start -a android.intent.action.CALL -d tel:'+mobileNo
    os.system(command)
    
# to send message
def sendMessage(message, mobileNo, name):
    from engine.helper import replace_spaces_with_percent_s, goback, keyEvent, tapEvents, adbInput
    message = replace_spaces_with_percent_s(message)
    mobileNo = replace_spaces_with_percent_s(mobileNo)
    speak("sending message")
    goback(4)
    time.sleep(1)
    keyEvent(3)

    # open sms app
    tapEvents(443.6, 2204.1)
    # start chat
    tapEvents(810.2, 2227.1)
    # search mobile no
    adbInput(mobileNo)
    # tap on name
    tapEvents(414.6, 635.7)
    # tap on input
    tapEvents(390.6, 2260.1)
    # message
    adbInput(message)
    # send
    tapEvents(984, 1348.4)
    speak("Message sent successfully to "+name)
