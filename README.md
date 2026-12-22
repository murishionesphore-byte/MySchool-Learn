# MySchool Learn

An offline English school for Grades 1 to 12, where anyone can learn to read and speak English. Built for refugee settlements and remote communities.
It runs on one computer with no internet. Other phones or computers on the same Wi-Fi or local network can use it too.

## Start it
- Double-click `start_myschool_learn.bat`. It opens http://127.0.0.1:5070 on this computer only.
- For a classroom, use `start_for_classroom_network.bat`. The window shows the address that pupils' devices should open.
- It needs Python 3: `pip install -r requirements.txt`.

## Pupils
- Each grade has its own tab. Not sure where to start? Open "Find your level" on the home page. Adults can start at Grade 1 too.
- Lessons are grouped into units. Every English lesson starts with a warm-up and moves through sounds, conversation, new words, grammar, speaking, reading, questions, "Listen and write" (dictation, marked word by word), writing, a class activity and homework.
- In a conversation or play, learners can choose a part. The recording stops at their lines so that they can say them.
- Each grade also has a poem, a class play, a class project and a 20-mark practice test with speaking and writing tasks. The best score is kept on that device.
- Every word and sentence has a Listen button. "Record" lets learners hear their own voice and compare. Recordings are never saved or sent.
- Recording works on the computer that runs the app. Browsers block the microphone for other devices on a plain local network, so those can listen and repeat only.
- Progress and written answers are saved in the browser on that device. No login is needed.

## Teachers
- Click "Teacher". The first time, you choose a teacher password.
- Every lesson has a teaching plan with timed steps, help for mixed classes and mistakes to look for. English lessons are planned as two 40-minute periods. Answers show only when you are signed in.
- Lessons, plans and tests can be printed for classes without devices. Signed-in teachers can open the answers for any test.
- When signed in, you can add or edit lessons for any grade and upload extra materials such as PDFs, pictures, audio or video.

## Content
- 112 original English lessons (8 per grade, 16 in Grades 3 and 4), 48 reading stories, 12 poems, 12 class plays and 12 class projects, written for this app and free to share.
- The order follows the common pattern of school English courses: letter sounds first, then everyday conversation, then discussion, essays and speeches. Each grade shows an approximate CEFR level, from Pre-A1 to C1. The levels are the author's estimate, not an official rating.
- Lessons are set in everyday African life: health, community, history, science and stories.
- Early grades focus on phonics and sight words. Middle grades focus on reading to learn. Upper grades focus on argument, poetry, drama and critical reading.
- English lessons, poems, plays and projects are in `content/english_XX.json`, stories in `content/grade_XX.json`, and extra test questions in `content/test_XX.json`. New lessons in those files are loaded at the next start.
- Before using it in a school, have teachers review the lessons against the national curriculum.

## Data
- `data/learn.db` holds the lessons, files and the teacher password (stored hashed).
- `data/files/` holds uploaded materials.

## Audio narration
- Every reading, word and practice sentence has a recording made with Piper, a free offline AI voice (`voices/en_US-lessac-medium.onnx`). Pupils press "Listen".
- Narration is slower for Grades 1–4 and normal speed for older grades.
- When a teacher saves a new or edited lesson, its audio is recorded again automatically within about a minute.
- To record everything again: `python record_audio.py --all`. To record one lesson: `python record_audio.py --only <lesson id>`. To record some grades: `python record_audio.py --grades 7-12`.
- Lessons without a recording fall back to the device's own voice. Pupils can choose that voice from a list.
- Recording needs `pip install piper-tts` and ffmpeg. Pupils only need a browser.

## Setting up the voice
The voice model is not stored in this repository. Download `en_US-lessac-medium.onnx` and `en_US-lessac-medium.onnx.json` from
https://huggingface.co/rhasspy/piper-voices/tree/main/en/en_US/lessac/medium into a `voices/` folder, then run `python record_audio.py`.
Check the voice's model card for its licence before distributing recordings.

## How it was built
Designed and directed by Murishi Onesphore and built with Claude Code (Anthropic). Claude wrote the code and drafted the lessons. Every lesson should be reviewed by a teacher before use.
