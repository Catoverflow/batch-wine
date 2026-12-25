# Batch Wine

![Batch Wine](demo.gif)

A mod for Probably Stolen. Box-select berries and drop them on a wine bottle: that bottle and every other open wine bottle in the same container get berries, a set number each. Berries that are not needed stay where they were.

批量酿酒：框选荧光莓并拖到一个酒瓶上，该酒瓶和同一容器里其他未发酵的酒瓶都会按设定数量分到莓果，用不完的莓果留在原处。

With yeast in the selection, every bottle that has its berries gets yeast as well, and the ones that also have enough water start fermenting. A yeast packet is put into each bottle, with or without water, and used up at the start; the strongest go first, Super Yeast before Yeast. The Yeast Bioreactor is never put in: it serves every bottle that has its water and no packet, and stays where it was. With the bioreactor selected, only packets that ferment faster than it (Super Yeast) are put in. Yeast selected alone does only this. Yeast that is not needed stays where it was. Yeast and bioreactors from other mods work the same way when they carry the game's yeast tags; a synthetic one makes counterfeit wine, as it does in the bottle.

把酵母一起选中，莓果数量够的酒瓶还会分到酵母，其中水也够的直接开始发酵。酵母包每瓶放入一包（水不够的也放），开始发酵时消耗，发酵快的先放，超级酵母先于酵母。酵母生物反应器不会放进瓶里，只供水够、没放酵母包的酒瓶使用，自身留在原处；同时选中反应器时，只放比它发酵快的酵母包（超级酵母）。只选酵母则只做这一步。用不上的酵母留在原处。其他模组的酵母和反应器只要带有游戏的酵母标签，用法相同；合成酵母类的反应器同样会酿成赝品。

A selected stack of berries or yeast packets (mods such as [Automated Hydroponic Machine](https://steamcommunity.com/sharedfiles/filedetails/?id=3852022040) stack them) counts as that many of them. They are split off one by one as they go into the bottles, and the rest stay in the stack.

框选的一叠莓果或酵母包（[全自动水培机](https://steamcommunity.com/sharedfiles/filedetails/?id=3852022040)等模组会把它们叠起来）按叠里的数量算。放进酒瓶时一个一个拆出，用不上的留在原来那一叠里。

A selected [Item Drawer](https://steamcommunity.com/sharedfiles/filedetails/?id=3849397295) of berries or yeast packets counts as that many of them. They are taken out one by one as they go into the bottles, and the rest stay in the drawer.

框选的[物品抽屉](https://steamcommunity.com/sharedfiles/filedetails/?id=3849397295)里如果是莓果或酵母包，就当作选中了里面的全部莓果或酵母包。放进酒瓶时一个一个取出，用不上的留在抽屉里。

## Settings

- **Berries per bottle** (1 to 3, default 2). Three leave no room for a yeast packet; the bioreactor needs none.
- **Best mix** (default on). Picks the berries for each bottle so it reaches the highest quality with the weakest berries that do. It counts the water already in the bottle and one yeast; a bottle without water yet is taken to get the purest. Points other mods add to every wine, such as a brewing upgrade, are counted too.
- **Redraw once per drop** (default on). The game redraws a whole container for every change to an item in it, so with many bottles side by side a drop redrew every bottle hundreds of times. With this on, each container is redrawn once when the drop is done. Mods that keep their own redraw savings off while another mod patches the game's redraw (Pa's optimization) do so while this is on.

## How the game scores a bottle

Score = the berries' worth (condition 2, 1, 0 or -1) + 1 for two or more berries + 1 for yeast + the water (+1 for the two purest tiers, then 0, -1, -2, -3).

| Score | Quality |
|---|---|
| 6 and up | Master Vintage |
| 5 | Reserve |
| 3 to 4 | Production |
| 2 | Homebrew |
| 1 | Bucket Brew |
| 0 and below | Undrinkable |

## Install

Subscribe on the [Steam Workshop](https://steamcommunity.com/sharedfiles/filedetails/?id=3848227969), or copy the `BerryBottler` folder into the game's `Mods` folder. Then activate the mod in the game's mod list and restart.

## Build

Needs Mono's C# compiler (`csc` or `mcs`) and the game installed.

```sh
./build.sh            # builds into dist/BerryBottler
./build.sh install    # also copies it into the game's Mods folder
```

Set `GAME_DIR` if the game is not in the default Steam library. Built for game versions 1.0.1.5 and 1.0.2.1 (beta).

## License

MIT
