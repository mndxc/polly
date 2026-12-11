# Soundboard web panel mockup

Clickable mockup (2026-12-11): https://claude.ai/artifact/C2XDoaJ2aTyYPD8p5dfqMh (private to the owner until shared).

`soundboard-web-panel.dc.html` is its source. It shows big tiles, tabs (All / Favorites / Our clips / Imported), live search, a "Just clipped" bar for trimming and naming the newest clip, and a Playing/Stop bar.

How it connects to Discord: the panel is a remote control. Clicking a tile tells Polly's server to play the sound, and Polly plays it into the voice channel, so everyone hears it in Discord. Nothing plays in the browser.
