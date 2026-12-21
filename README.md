# MySchool Learn

An offline reading school for Grades 1 to 12, built for refugee settlements and remote communities.
It runs on one computer with no internet. Other phones or computers on the same Wi-Fi or local network can use it too.

## Start it
- Double-click `start_myschool_learn.bat`. It opens http://127.0.0.1:5070 on this computer only.
- For a classroom, use `start_for_classroom_network.bat`. The window shows the address that pupils' devices should open.
- It needs Python 3: `pip install -r requirements.txt`.

## Pupils
- Choose a grade, read the story, learn the new words, answer the questions and press "I finished this lesson".
- "Read aloud" uses the computer's built-in voice, so it works offline.
- Progress and written answers are saved in the browser on that device. No login is needed.

## Teachers
- Click "Teacher". The first time, you choose a teacher password.
- When signed in, you can add or edit lessons for any grade and upload extra materials such as PDFs, pictures, audio or video.

## Content
- 48 original lessons (4 per grade), written for this app and free to share.
- Lessons are set in everyday African life: health, community, history, science and stories.
- Early grades focus on phonics and sight words. Middle grades focus on reading to learn. Upper grades focus on argument, poetry, drama and critical reading.
- The lesson text is in `content/grade_XX.json`. New lessons in those files are loaded at the next start.
- Before using it in a school, have teachers review the lessons against the national curriculum.

## Data
- `data/learn.db` holds the lessons, files and the teacher password (stored hashed).
- `data/files/` holds uploaded materials.

## Audio narration
- Every lesson has a recorded narration made with Piper, a free offline AI voice (`voices/en_US-lessac-medium.onnx`). Pupils press "Listen".
- Narration is slower for Grades 1–4 and normal speed for older grades.
- When a teacher saves a new or edited lesson, its audio is recorded again automatically within about a minute.
- To record everything again: `python record_audio.py --all`. To record one lesson: `python record_audio.py --only <lesson id>`.
- Lessons without a recording fall back to the device's own voice. Pupils can choose that voice from a list.
- Recording needs `pip install piper-tts` and ffmpeg. Pupils only need a browser.

## Setting up the voice
The voice model is not stored in this repository. Download `en_US-lessac-medium.onnx` and `en_US-lessac-medium.onnx.json` from
https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/lessac/medium into a `voices/` folder, then run `python record_audio.py`.
Check the voice's model card for its licence before distributing recordings.

## How it was built
Designed and directed by Murishi Onesphore and built with Claude Code (Anthropic). Claude wrote the code and drafted the lessons. Every lesson should be reviewed by a teacher before use.
