# Chop Chop: the playtester on a game we did not make

[Chop Chop](https://github.com/UnityTechnologies/open-project-1) is a third-person action-adventure made by Unity and
its community (Apache-2.0, Unity 2020.3.17f1, development ended in December 2021). No bugs are planted here: whatever
the playtester reports is either a real problem in the game or a false report.

This folder holds only our adapter. The game itself is not copied into this repository and is not changed, apart from
one line in its package manifest that points at the SDK. It also stays on its own Unity version, because upgrading the
engine could add bugs that are ours, not the game's.

- `ChopChopGame.cs` plays through a virtual keyboard, so actions pass through the game's real input map and menus.
- `ChopChopBuild.cs` scans each location for start points (entrances, characters, items) and builds the Windows player.

```powershell
git clone --depth 1 https://github.com/UnityTechnologies/open-project-1 external\chop-chop
.\integrations\chop-chop\install.ps1 -Game external\chop-chop
& "C:\Program Files\Unity\Hub\Editor\2020.3.17f1\Editor\Unity.exe" -quit -projectPath external\chop-chop\UOP1_Project -executeMethod ChopChopBuild.Build -logFile build.log
# Unity exits with 0 even when a build fails, so check that the log says "[ChopChopBuild] Succeeded".
python scripts\check_integration.py --game external\chop-chop\UOP1_Project\Builds\Windows\ChopChop.exe
```
