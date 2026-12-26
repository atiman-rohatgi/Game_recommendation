# Project journal

A record of what we found, what we decided and why, including the things we chose not to do.

**How to use this file (people and AI agents)**

- Read it before changing the project, so settled decisions aren't reopened by accident.
- Add an entry whenever something is decided, changed, rejected or postponed.
- Don't rewrite old decisions. If one changes, update its status and add a new dated entry to the log.
- This file is in a public repo: no secrets or private information.

**Statuses:** `Approved` (agreed, not built) · `Done` · `Not now` (postponed) · `Open` (not decided)

## Current status

| ID | Item | Status |
| --- | --- | --- |
| E1 | Popularity drowns out what a game is about | Done |
| E2 | Some games use another game's vector | Done |
| E3 | Low ratings still count as likes | Done |
| E4 | The evaluation script grades the engine against itself | Not now |
| E5 | Learn from players' likes (hybrid recommender) | Not now |
| E6 | Get review data covering more games | Not now |
| E7 | Games are looked up by name instead of ID | Done |
| E8 | Strong dislikes can outweigh a mild like | Done |
| E9 | Reloading the page sends users to login | Done |
| E10 | Tags count too little, publisher and text too much | Done |
| E11 | Quality is barely considered when ranking | Done |
| E12 | Likes and dislikes barely change the results | Done |
| E13 | Mixed tastes get blended into a middle ground | Not now |

**The engine work is closed as of 2026-12-26.** E4, E5, E6 and E13 are kept as future improvements.

E1 to E3 were built on 2026-12-22, and E7 to E12 on 2026-12-26. Their entries below describe the app as it was before each repair. Building anything else starts only when the owner says so.

## Future improvements

Ideas outside the engine, saved by the owner on 2026-12-26. None are approved to build. Engine ideas for later are E4, E5, E6 and E13 above.

| ID | Item | Notes |
| --- | --- | --- |
| F1 | Profile page with saved games and ratings | Picked games and their ratings stay saved for each user until they remove them. Nothing blocks this: accounts already exist, but the database only stores users, so it needs a table for each user's games and ratings. Decide whether to save likes and dislikes on recommendations too. This would replace the current rule that a reload clears picked games. |
| F2 | Make the app faster | Not investigated yet. Measure first to find what is slow. |
| F3 | Improve how the website looks | Nice to have, low priority. |
| F4 | Clean up the datasets and archive folders | `datasets/archive (2)` and `datasets/copy` look like they hold older or duplicate files. Compare them before deleting anything, because they aren't in git. |

## Engine findings

Background: the engine doesn't learn from players. Each game is turned into a vector (a list of numbers) from its description, tags, publisher and stats. The app averages the vectors of the games a user picks, weighted by rating, and returns the nearest games.

### E1. Popularity drowns out what a game is about

**Status:** Done (2026-12-22)

- **Problem:** reviews per year goes into the vector without log scaling. A few huge games have extreme values, up to 150 standard deviations above average.
- **Evidence:** for the 100 most-reviewed games, the three stats (age, reviews per year, quality score) typically make up about 88% of the vector before compression. Stardew Valley's nearest games are Rust, Dota 2 and Cyberpunk 2077.
- **Planned fix:** log-scale the review counts and cut the stats' weight from 1.0 to 0.3. In a trial, Stardew Valley's nearest games became Sun Haven, Littlewood and Farm Together 2.
- **Caution:** the trial scored 12.4% against 11.7% today on the test described below. That gap is within the margin of error, so the gain is visible in examples but not proven by the score.
- **Where:** `the_engine/engine_testing.ipynb`, the vector creation cell.

### E2. Some games use another game's vector

**Status:** Done (2026-12-22)

- **Problem:** the app matches games to vectors by row number. There are 88,886 vectors but only 88,884 games.
- **Cause:** two games with blank names (Steam app IDs 1034230 and 1467600) were in the list when the vectors were made. `the_engine/llm.ipynb` later removed them from the game list, but their vectors stayed. Every game after them is therefore off by one row, then by two.
- **Evidence:** re-encoding game descriptions and comparing them with the stored vectors showed the shift starting at row 66,265 and growing at row 80,160.
- **Example:** "Symphony of Stars" uses the vector of "Tear of Titans".
- **Impact:** 22,619 games, about 25% of the catalog. All of them have zero recorded reviews, so well-known games are not affected and most users would rarely notice.
- **Planned fix:** remove the two leftover rows and rebuild the index so everything lines up. The backend will refuse to start if the number of games, vectors and index entries differ.

### E3. Low ratings still count as likes

**Status:** Done (2026-12-22)

- **Problem:** ratings from 1 to 10 are used as positive weights. A 1/10 still pulls recommendations towards that game, only less strongly. If a user picks a single game, the rating has no effect at all.
- **Evidence:** the `/recommend` code in `backend/app/main.py` multiplies each vector by its rating, averages them and normalizes the result.
- **Planned fix:** 5 is neutral, 6 to 10 pull towards similar games, and 1 to 4 push away at half strength. The slider starts at 7 instead of 5, so a game added without touching the slider counts as a mild like. If no game is rated above 5, the app asks for one instead of recommending.
- **Why half strength:** "not like this" is a vague signal, and pushing hard can lead to unrelated games.

### E4. The evaluation script grades the engine against itself

**Status:** Not now (owner's decision, 2026-12-22)

- **Problem:** `backend/app/evaluation.py` treats a game's nearest neighbours as the user's "likes", using the same vectors it is testing. The scores don't show whether real players would like the results.
- **Consequence of waiting:** don't quote that script's scores as proof of quality. The effect of E1 to E3 will be judged mainly by looking at examples.

### E5. Learn from players' likes (hybrid recommender)

**Status:** Not now (owner's decision, 2026-12-22)

- **Idea:** add "people who liked this also liked that" where there is player data, and keep using vectors for everything else.
- **Evidence:** the strongest result in the test below. A simple 50/50 blend scored lower than likes alone, so the mix would need tuning.

### E6. Get review data covering more games

**Status:** Not now (owner's decision, 2026-12-22)

- **Problem:** the review data with usernames covers 242 games, and 235 of them matched the catalog of about 89,000. This limits how useful E5 can be.

### E7. Games are looked up by name instead of ID

**Status:** Done (2026-12-26)

- **Problem:** the website and backend identify games by name, but names aren't unique. 652 games share a name with at least one other game (316 names).
- **Cause:** the backend sends only names and platforms, never the Steam app ID, so a name is all the website can send back.
- **Effects:** liking or disliking a game with a shared name crashes the `/feedback` request, and the like isn't saved. Picking a game with a shared name can select the wrong one.
- **Evidence:** running the `/feedback` lookup on "home" raises a `TypeError`.
- **Planned fix:** return app IDs from search and recommendations, send them back from the website, and look games up by ID. `df_games.csv` already has the IDs.
- **Quick fix if needed sooner:** make `/feedback` take the first match, as `/recommend` does. This stops the crash but can still pick the wrong game.
- **Where:** `backend/app/main.py` and `frontend/app/page.tsx`.

### E8. Strong dislikes can outweigh a mild like

**Status:** Done (2026-12-26)

- **Problem:** a 6 pulls with weight 1, but a 1 pushes with weight 2 even at half strength. If the two games are similar, the dislike wins and the results are unrelated.
- **Evidence:** Stardew Valley at 6 with Sun Haven at 1 returned Blackwell Unbound and House with Puzzles. With Stardew Valley at 8, the results were mostly related, with one odd one (Mafia).
- **Possible fix:** cap the total push from dislikes so it always stays below the total pull from likes.

### E9. Reloading the page sends users to login

**Status:** Done (2026-12-26)

- **Problem:** opening or reloading the home page redirects to the login page, even when a login token is saved in the browser.
- **Likely cause (not confirmed):** the page checks for the token before the saved one has loaded.
- **Where:** the first `useEffect` in `frontend/app/page.tsx`.

### E10. Tags count too little, publisher and text too much

**Status:** Done (2026-12-26)

- **Current weights:** text 2.5, publisher 2.5, tags 2.0, stats 0.3. Average share of a game's vector before compression:

| Signal | All games | 1,000 most-reviewed games |
| --- | --- | --- |
| Text (description) | 54% | 45% |
| Tags, genres and categories | 35% | 29% |
| Publisher | 9% | 15% |
| Stats (age, reviews per year, quality score) | 2% | 10% |

- **Proposed fix:** publisher 1.0 and text 1.5, with tags and stats unchanged. This means changing two numbers in `scripts/build_vectors.py` and rebuilding (about 30 seconds). The text embeddings are reused.
- **Evidence:** 18.9% against 18.2% now in the second test below. The gain is 0.7 points, give or take 0.3. RimWorld's nearest games gain Oxygen Not Included, Factorio and Surviving Mars.
- **Publisher signal is weak:** 77% of games have none, because only the 500 commonest words are kept. Some of those words are "ltd", "inc" and "llc", so unrelated companies can look alike. Matching exact publisher names instead made no measurable difference.
- **Tried without a clear gain:** matching each liked game separately instead of averaging, and favouring popular games.

### E11. Quality is barely considered when ranking

**Status:** Done (2026-12-26)

- **Problem:** results are ranked only by similarity. About 4% of top-5 results are poorly rated (under 60% positive, after adjusting for few reviews).
- **Possible fix:** add 0.2 x quality to the similarity score, where quality is the share of positive reviews, pulled towards 70% for games with few reviews. The catalog already has this data and no rebuild is needed.
- **Evidence:** against the full catalog, the hidden game was in the top 50 for 21.4% of players, up from 18.2% (gain of 3.1 points, give or take 1.4). Poorly rated results fell from 4% to 1%.
- **Caution:** among the 235 well-known games the gain was only 0.2 points, give or take 0.2. Much of the full-catalog gain comes from preferring better-known games, which this test favours.

### E12. Likes and dislikes barely change the results

**Status:** Done (2026-12-26)

- **Problem:** after disliking the top result and pressing Re-recommend, the same game is still shown 84% of the time. A liked game is always shown again. One like replaces 0.4 of the 5 results on average.
- **Possible fix:** don't show games again once they are liked or disliked, and raise the feedback step from 0.1 to about 0.3 for likes. Keep dislikes weaker than likes.
- **Where:** the `/feedback` code and the re-recommend path in `backend/app/main.py`.

### E13. Mixed tastes get blended into a middle ground

**Status:** Not now (owner's decision, 2026-12-26: future improvement)

- **Problem:** Counter Strike 2 with Stardew Valley gives Terraria, PAYDAY 2, Arma 3, Dota 2 and Team Fortress 2, with no farming games.
- **Idea:** group similar picks and give each group its own share of the results. This gives Counter Strike Source, Fields of Mistria, Insurgency, Littlewood and Rainbow Six Siege.
- **Evidence against:** it scored the same or slightly worse among 235 games, and clearly worse against the full catalog (13.4% against 18.2%). That test favours famous games, so it may undervalue this idea, but the gain is not proven.

### Tried on 2026-12-26 without a clear gain

- Cleaner tags (no Steam features such as cloud saves, softer vote counts): better alone (16.2% against 13.8%), but only 0.2 points better inside the engine, within the margin of error.
- Short descriptions only, or the chatbot's text, instead of full descriptions: no difference.
- Extra variety in results: only 5% of top-5 lists contain two near-identical games.
- Not tested: a larger text model. The current one cuts off 54% of descriptions, but the text results above suggest a small gain. It would need a download and re-reading every description.

### How these were found

1. Read the notebooks that build the vectors and the backend code that uses them.
2. Compared the number of vectors with the number of games, then traced the mismatch.
3. Measured how much of each vector comes from stats rather than content.
4. Looked at the nearest games for well-known titles.
5. Ran a one-off test on `datasets/review datasets/steam_game_reviews.csv` (about 990,000 reviews): hide one liked game for each of 4,000 players, then check whether it is ranked in the top 10 of 235 games.

| Method | Found the hidden game |
| --- | --- |
| Random | 4.5% |
| Most popular | 8.7% |
| Current engine | 11.7% |
| E1 trial | 12.4% |
| Tags only | 13.1% |
| 50/50 blend | 18.1% |
| Learned from players' likes | 20.4% |

The margin of error is about 1 percentage point. Common usernames can mix several people together. The test script was temporary and is not in the repo.

**Second test (2026-12-22, after E1 to E3):** same data and the same idea, with 22,964 test players. Weights were chosen on a separate group of players. These scores can't be compared with the first table because the players differ. The margin of error is about 0.5 points.

| Method | Found the hidden game |
| --- | --- |
| Random | 4.2% |
| Most popular | 10.4% |
| Only publisher | 8.4% |
| Only stats | 10.4% |
| Only tags | 13.8% |
| Only text | 14.4% |
| Engine before E1 to E3 | 15.4% |
| Engine now | 18.2% |
| Engine with E10 weights | 18.9% |
| Learned from players' likes | 23.2% |
| Players' likes blended with the current engine (70/30) | 23.4% |

This confirms that the E1 and E2 rebuild improved the results, which the first test could not show. It only covers 235 mostly popular games, so it says little about the rest of the catalog.

## Decision log

### 2026-12-26

- Saved four ideas for later (F1 to F4). Nothing was built.
- Added a "Games You Liked" list below the recommendations, because E12 hides liked games from Re-recommend. Removing a game from the list also removes its like. Get Recommendations clears the list, since it starts a fresh profile. Only the website changed.
- Looked for improvements that don't use other players' data, with tests and an online search (E11 to E13).
- The owner approved E11 and E12, postponed E13, and closed the engine work.
- **E11:** the 1,000 most similar games are re-ranked by similarity + 0.2 x quality. In 150 random tests this gave the same top 5 as scoring every game. No rebuild was needed.
- **E12:** Re-recommend no longer shows games the user has liked or disliked. A like now pulls at 0.3 (was 0.1) and a dislike pushes at 0.15 (was 0.1). All dislikes together are limited to half the pull, as with ratings. Clicking the same button twice now removes the like or dislike; before, it was counted twice.
- Get Recommendations still starts fresh, so the same picks and ratings always give the same results.
- Checked E11 and E12 through the API and the website on a temporary database.
- Decided that reloading the page should keep clearing the picked games. This is intended, not a bug.
- The owner approved and started the build of E7, E8, E9 and E10.
- **E7:** search, recommendations, `/recommend`, `/feedback` and `/game-details` now use Steam app IDs. `/recommend` takes `app_ids` instead of `game_titles`, and `/feedback` takes `app_id` instead of `game_name`. Search lists exact names first, because searching "Escape" showed none of the four games with that name, and shows each game's year and publisher. Special characters in a search no longer cause errors. The AI chat still finds `[bracketed]` games by name.
- **E8:** all dislikes together can push at most half as hard as the likes pull. In three examples, results stayed close to the liked game up to that point and drifted away beyond it.
- **E9:** the page now checks the saved login directly, so a reload keeps you signed in. The likely cause was right. An expired login now goes to the login page instead of failing silently.
- **E10:** publisher weight is 1.0 and text weight is 1.5. The vectors and index were rebuilt. To undo, restore the old weights in `scripts/build_vectors.py` and run it again.
- Checked through the API and the website with real login code on a temporary database. The PostgreSQL database and the AI chat were not exercised.

### 2026-12-22

- Approved the E10 weights (publisher 1.0, text 1.5) as a later step. They have not been applied and nothing was rebuilt.
- Postponed collaborative filtering (E5) and the extra review data it needs (E6), because it is a big step.
- Measured how much each signal counts and tested other weights (E10).
- Built E1, E2 and E3:
  - `scripts/build_vectors.py` drops embedding rows 66265 and 80161, log-scales reviews per year, weights the stats at 0.3, and rebuilds the vectors and index (about 30 seconds, 3 GB of memory). Rerun it whenever `df_games.csv` or the embeddings change. The two row numbers only apply to the current embeddings file.
  - The backend won't start if the games, vectors and index don't match.
  - `/recommend` uses the new rating scale and returns a 400 with a message when no recognized game is rated above 5. The website shows that message, and the slider starts at 7.
- Checked: 163 sampled games line up with their embeddings, the backend rejects the old mismatched files, ratings behave as planned through the API and the website, and the type check passes. The tests used a stand-in user, so real login and the database were not exercised.
- Stardew Valley's nearest games are now Farmer's Dynasty, Big Farm Story, Staxel and Littlewood.
- To undo the rebuild, copy both files from `backups/2026-12-22/` to `backend/saved_artifacts/`. The old files are mismatched, so the backend's `check_artifacts` call must be removed too.
- Found E8 and E9 while testing. Postponed by the owner.
- The owner started the build of E1, E2 and E3.
- Found E7 while checking the code before the build. Postponed as a future repair, including the quick crash fix.
- Approved E1, E2 and E3 for repair. Building has not started.
- Settled the rating scale for E3: neutral at 5, slider starts at 7, dislikes at half strength.
- The rebuild will be one script, `scripts/build_vectors.py`, that reuses the saved text embeddings. The notebooks don't need to be rerun.
- The current vectors and index will be copied to `backups/`, which git will ignore.
- Decided to skip a scored before and after comparison. The build only gets basic checks that it works.
- Decided not to work on E4 for now.
- Started this journal.
- Flattened `frontend/frontend` into `frontend` and updated `dev.sh`.
- Rewrote the README. Left out the Docker, AWS, rate limiting, caching and response time claims because the code didn't show them.
- Kept the default "Create Next App" browser tab title.

### 2026-12-21

- Merged the full Whats_next.io app into this repo and removed the older flat copies of its files.
- Kept models, datasets, databases, local tools and private notes out of git because of size or privacy.
- Replaced a hardcoded API key in `the_engine/llm.ipynb` with an environment variable.
