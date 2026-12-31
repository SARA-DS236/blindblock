# Blindblock
By Sara DS.
A puzzle audiogame based on Blankblock ( By Lighttech Interactive, 2006). It's played with keyboard, mouse, and screen reader (NVDA) speaking every menu and message. There is also a visual mode for sighted players.

## How to play
The board is a square full of pieces with a single hole. Your goal is to leave **one piece**.

- **Jump:** select a piece with Space, move to a hole two squares away in a straight line (horizontal or vertical) with a piece in between, and press Space. The piece in between is removed. Diagonals and longer jumps are not allowed.
- **Shift:** press Enter on a piece, then an arrow key, to move it one square into a neighbouring hole. It costs points. Escape cancels.
- **Coordinates:** x,y like a graph. Square 1,1 is at the bottom left; x grows to the right and y upwards. You start right on the hole.
- **Dead board:** if no jumps are left and you cannot afford a shift, you lose. A dead board does not make a record.

## Difficulties
Beginner 3 by 3, intermediate 9 by 9, advanced 12 by 12, expert 20 by 20 and master 32 by 32. The hole appears at a random place, and the game avoids repeating it in consecutive games.

## Points
- Each piece removed gives 10.
- Emptying a row or a column gives a bonus (the same for both, once per line): 5 in beginner and intermediate, 6 in advanced, 10 in expert and 16 in master.
- A shift costs 10 points in beginner, 40 in intermediate and advanced, 50 in expert and 60 in master. Each shift already made makes the next one more expensive: 100 % of the base cost in beginner (10, 20, 30...) and 25 % in the others.
- When you win you add 5 points for every piece the board started with, plus a time bonus that starts at 2 points per piece and drops 1 every 5 seconds.

## Keys
The main ones:
- Arrows: move. Ctrl with arrows: go to the edge.
- Space: select and drop. Enter then an arrow: shift. Escape: clear the selection, or leave.
- O: coordinates. T: time. S: score. B: percentage cleared. C and R: scan column and row. X: which piece is selected. G: go to it. V: announce coordinates while moving. H: record. P: pause. F5: save.
- F1 to F4 and F6 with F7: music volume. Shift with F6 and F7: effects volume.
- Ctrl and F1: quick help. Enter for the next section, Backspace to go back, R to repeat and Escape to exit.

## Saving and loading
There are 5 slots. Save with F5 or when leaving the game with Escape. **A position can only be loaded once**: loading it empties the slot and it cannot be saved again as it is until you make a move. Saving a position that is already in another slot replaces that copy. This stops anyone from repeating the same point without limit.

## Records
The 10 best of each difficulty are kept, only for won games and only on your computer. Set your name in Options.

## Options
Language (English or Spanish), screen reader speech, announce coordinates, volumes, visual mode, rival alerts (for the online mode) and player name.

## Mouse and playing without a screen reader
The game was designed for the keyboard and a screen reader, and that has not changed. If you can see the screen, you can also use the mouse, and it never gets in the way of the keyboard: it only acts when you click, so moving it does nothing. In the menus, click an option to choose it and use the wheel to move up and down. In the game, click a square to take the cursor there: if it holds a piece the click selects it, and if a piece is already selected the click jumps to that hole. Clicking the selected piece again, or right clicking, drops the selection. The buttons on the right of the board do the same as the keys (shift, pause, scan row and column, save, leave and quick help), with the key written on each one. Every screen has a Back button and a quick help button, and the last section of the quick help explains all this. To type text, such as your name or an address, you still need the keyboard. Everything needs visual mode on, and with it off the mouse does nothing.

If no screen reader is running, the game does not speak: it never uses the Windows voice. Sounds work as usual, and with visual mode on every message appears in a strip at the bottom of the screen.

## Playing online
One player creates a room from the Play online menu and the other joins by typing its address. It works on the same computer, in the same house or on a private network such as Radmin. The first time you create a room, a wizard explains the permission Windows needs and asks for it for you. Both players get the same board, whoever clears it first wins, and a rematch can be requested at the end. There is no pause, no saving and no records online. If you play over Radmin, whoever creates the room should allow the permission on every network. An antivirus or firewall from another brand (for example Norton) can block the connection even when Windows allows it: add Blindblock to its exceptions or turn it off for a moment while you play. If the connection drops in the middle of a race, the game tries to reconnect by itself for about 55 seconds and your rival can keep playing meanwhile. 

## Updates
Each time the game starts it looks on GitHub for a newer version. It only tells you; it never installs anything by itself. To install it, choose Check for updates in the main menu: the game downloads the new version, checks that the download is intact, closes, replaces its files and opens again, keeping your options, saved games and records. If something fails, nothing is changed or the previous version is restored. The search only contacts GitHub and sends nothing about you besides what any web page request sends. You can turn the search at startup off in Options. The game folder must be somewhere you can write, such as Documents. You can always download the latest version by hand from the game's page on GitHub.

## Cheating
If a tool such as Cheat Engine is detected while you play, the game warns you and closes. The score is also checked against editing. This is a simple measure; in the online mode the server validates every move.

## If something goes wrong
- If the screen reader does not speak, make sure NVDA is running before starting the game.
- If the game stops speaking, or you cannot see the screen after changing visual mode, press Control, Shift and A. It turns on screen reader speech and visual mode, and works at any moment, even in the menus.
- On an unexpected error the game says so out loud and saves the details in `userdata/crash.log`.
- Your options, saved games and records are in the `userdata` folder. If you edit those files by hand, the game detects it and ignores them.

## Credits
- Original idea: Blankblock, by Lighttech Interactive (2006), idea by Robert Osztolykan.
- This version, Blindblock, is a new reimplementation.
- Audio engine: OpenAL Soft (included, LGPL).
- Libraries: pygame-ce, accessible_output2, soundfile, numpy and psutil.
- Developed by Sara DS.
- Thanks to Arcadian, Chopin and Dhegwork-adakly for testing the game and giving feedback to enhance this project.
