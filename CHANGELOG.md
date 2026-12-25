# Changelog

What changed for the people using Polly. The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and versions follow [Semantic Versioning](https://semver.org/).

## [Unreleased]

### Added
- **A profile picture:** a parrot wearing headphones.

### Security and privacy
- **Only people in the call can clip it.** Before, anyone who could see the soundboard could. When Polly moves to another channel, it forgets what it heard in the old one.
- **60 seconds now means 60 seconds.** If someone went quiet, their last minute used to stay in memory until they spoke again, someone clipped or Polly left, and their words could stay after that. `/privacy` now forgets your words at once too.
- **Only someone who can manage the server can use `/panel`**, because it makes Polly remove other messages from the channel. Deleting the soundboard's first message now stops that.
- **Uploads can't use up the computer's memory or open other files on it.** Two are handled at a time.
- **Names can't notify anyone**, even one like "@everyone". Polly's posts still show who clipped, but no longer notify them.

### Fixed
- **Polly no longer goes deaf for up to 30 seconds** after some connection hiccups, and one unexpected error no longer turns off "clip that" until a restart.
- **Pressing a sound just as Polly joins** no longer breaks off the join.
- **Buttons left over from a deleted sound** can't end up working on a new one, and deleting a sound while it's being trimmed leaves nothing behind.
- **A sound called "clip" and a huge number** no longer stops new clips from saving. A clip whose name is being taken by an upload is posted as usual.
- **On a Mac, Polly no longer keeps a processor core busy for the whole call.** It also uses about 1 GB of memory instead of up to 3.6.
- **A quick "clip that" on its own is no longer ignored.** The check that filters out coughs and laughs was too strict.

### Changed
- **Pressing a sound again restarts it at once**, without the 0.1 seconds of silence there used to be. Long sounds also start a little sooner.
- **A soundboard holds up to 500 sounds**, and Polly stops saving when its computer has less than 2 GB of disk space left.
- **The "Polly is listening" notices no longer pile up in #clips.** There's one while Polly is in a call, posted without a notification, and none when it isn't.
- **Deleting a clip removes its post from #clips**, instead of leaving a "was deleted by" message behind.
- **Soundboard buttons stay where they are:** oldest first, with new ones at the end. Renaming a sound no longer moves its button. **Edit sounds** is still A to Z.
- **New clips are named after the last thing said in them**, instead of *clip 7*. Clips with nothing usable in them still get a number.
- **Starts at** and **Ends at** only list times that make sense: ends after where the clip starts, and starts before where it ends. Times get closer together when there's less of a long clip to choose from.
- **`/clip` saves the last 60 seconds** unless you ask for fewer. Saying "clip that" and the button still save 15.
- The activity log also notes how long each action took, how many people were in the call, and forms that were opened. `python tools/usage.py` sums it up.

## [0.1.0] - 2026-12-24

The first release: everything built so far.

### Added
- **Soundboard:** a button for every sound in `#soundboard`, which Polly sets up and keeps tidy by itself.
- **Clips:** say "clip that" or press **Clip that** to save the last 15 seconds of the call.
- **Clip posts** in `#clips` with the audio, who said what, a picture of who talked when, and controls to trim, rename and delete.
- **Uploads** of common sound formats up to 60 seconds, all evened out to about the same volume.
- **Edit sounds** on the soundboard, to rename or delete any sound.
- **Joining by itself** when people are in voice, and coming back after a dropped connection.
- **`/privacy`** to leave your voice out of clips.

### Changed
- Sounds start sooner after a button press: Polly no longer waits for Discord to confirm the press, and skips quiet at the start.

[Unreleased]: https://github.com/mndxc/polly/compare/v0.1.0...main
[0.1.0]: https://github.com/mndxc/polly/releases/tag/v0.1.0
