using System;
using System.Collections.Generic;
using System.Linq;
using System.Reflection;
using HarmonyLib;
using UnityEngine;

// Batch Wine
//
// Filling wine bottles one berry at a time is slow. With this mod a box selection of berries
// dropped on a wine bottle is shared out: that bottle and every other open wine bottle in the
// same container get berries, as many per bottle as the setting says, until the berries or the
// bottles run out. Berries that are not needed stay where they were.
//
// What the game does when fermentation starts (WineHelper.StartFermentation):
//
//   score = berries' worth                      a berry's condition, where -1 counts 0 and -2 counts -1
//         + 1 if there are two or more berries
//         + 1 if there is yeast
//         + the water's worth                   +1, +1, 0, -1, -2, -3 from the purest tier down
//
// and what the score makes of the wine (WineHelper.GetWineQualityTier):
//
//   6 and up Master Vintage, 5 Reserve, 3 and 4 Production, 2 Homebrew, 1 Bucket Brew, else Undrinkable
//
// So points above a step are wasted until the next step. With "Best mix" on, the mod picks the
// berries for each bottle so that as many bottles as possible reach the highest step with the
// weakest berries that do it. It counts the water already in the bottle and one yeast; a bottle
// without water yet is taken to get the purest. Points that other mods add to every wine (a
// brewing upgrade) are measured on a spare bottle and counted too.
//
// The move itself is the game's: each berry goes into its bottle the way a drop would put it.
//
// Yeast in the selection is handed out as well, after the berries, to every bottle that has as
// many berries as the setting says. A yeast packet is put into the bottle, one each, the
// strongest first (Super Yeast ferments in one day, Yeast in two); a bottle with no room for
// one is left alone. A bottle that also has enough water then starts fermenting, and the game
// uses the packet up. The Yeast Bioreactor is yeast that is not used up (the game throws it
// back out of the bottle at the start), so it is never put in: it stays where it was, and a
// bottle with enough water and no packet starts with what the bioreactor would have given from
// inside: its yeast power, the point for yeast, and counterfeit wine if it is a synthetic one
// (other mods have those). Any item with the game's yeast tags counts. With the bioreactor selected, only packets
// stronger than it are put in. Yeast that is not needed stays where it was.
//
// A selected stack of berries or yeast packets (other mods stack them) counts as that many of
// them, and so does a selected drawer of them (Item Drawer): each is taken off only when it goes
// into a bottle, and goes back if the bottle has no room.
namespace BerryBottler
{
	public class Mod : IMod
	{
		public const string ID = "berry_bottler";

		public static bool enabled;

		public void Init(ModManifest manifest)
		{
			Settings.Init();
		}

		public void OnEnable()
		{
			enabled = true;
			Redraw.Apply(Settings.FastRedraw);
		}

		public void OnDisable()
		{
			enabled = false;
			Drop.suppress = false;
			Redraw.Apply(false);
		}
	}

	internal static class Settings
	{
		// A list of choices, not a number: the settings window draws a number as a slider that
		// does not show its value.
		private static readonly string[] COUNTS = { "1", "2", "3" };

		public static ConfigEntry<string> perBottle;

		public static ConfigEntry<bool> bestMix;

		public static ConfigEntry<bool> fastRedraw;

		public static int PerBottle => (perBottle != null && int.TryParse(perBottle.Value, out int count)) ? Mathf.Clamp(count, 1, 3) : 2;

		public static bool BestMix => bestMix == null || bestMix.Value;

		public static bool FastRedraw => fastRedraw == null || fastRedraw.Value;

		public static void Init()
		{
			ModConfig config = ModConfig.For(Mod.ID);
			perBottle = config.Define("PerBottle", "2", "Wine", () => L("cfg_per_bottle"), COUNTS, () => L("cfg_per_bottle_tip"), false);
			bestMix = config.Define("BestMix", true, "Wine", () => L("cfg_best_mix"), () => L("cfg_best_mix_tip"), false);
			fastRedraw = config.Define("FastRedraw", true, "Wine", () => L("cfg_fast_redraw"), () => L("cfg_fast_redraw_tip"), false);
			fastRedraw.OnChanged += on => Redraw.Apply(on && Mod.enabled);
		}

		private static string L(string key)
		{
			return ModHelper.GetLocalized(Mod.ID, key, new object[0]);
		}
	}

	// ------------------------------------------------------------------ the game's wine rules

	internal static class Wine
	{
		// The scores at which the wine steps up a quality, highest first.
		public static readonly int[] STEPS = { 6, 5, 3, 2, 1 };

		public static bool IsBerry(GameItem item)
		{
			return item != null && item.IsTag(WineHelper.BERRY_TAG) && item.IsTag(WineHelper.WINE_INGREDIENT_TAG);
		}

		// A wine bottle that has not started fermenting.
		public static bool IsOpenBottle(GameItem item)
		{
			return item != null && item.IsTag(WineHelper.WINE_CONTAINER_TAG)
				&& item.GetTagReadonly(WineHelper.WINE_CONTAINER_STATE).GetInt() == 0
				&& GeneralHelper.IsItemOwned(item) && GeneralHelper.MayPlayerInsertInto(item);
		}

		// What a berry adds to the score.
		public static int Worth(GameItem berry)
		{
			int condition = berry.GetTagReadonly(WineHelper.BERRY_CONDITION_INT).GetInt();
			return (condition < 0) ? condition + 1 : condition;
		}

		// What the water adds. A bottle that is still dry is taken to get the purest.
		public static int Water(GameItem bottle)
		{
			return (WaterHelper.GetCurrentCapacityML(bottle) > 0) ? WineHelper.GetWaterQualityScore(bottle) : 1;
		}

		// Yeast that the game hands back when fermentation starts.
		public static bool IsBioreactor(GameItem item)
		{
			return item != null && item.IsTag(WineHelper.WINE_YEAST_TAG) && item.IsTag(WineHelper.WINE_YEAST_REUSABLE_TAG);
		}

		// Yeast that fermentation uses up.
		public static bool IsYeastPacket(GameItem item)
		{
			return item != null && item.IsTag(WineHelper.WINE_YEAST_TAG) && !item.IsTag(WineHelper.WINE_YEAST_REUSABLE_TAG);
		}

		// How much a yeast takes off the fermentation time left each day (4 at the start).
		public static int Power(GameItem yeast)
		{
			return yeast.GetTagReadonly(WineHelper.WINE_YEAST_POWER_INT).GetInt();
		}

		// How many berries a bottle holds. `yeast` is whether it holds yeast.
		public static int Berries(GameItem bottle, out bool yeast)
		{
			int count = 0;
			yeast = false;
			foreach (GameItem inside in GraphUtils.FindAllChildrenType<GameItem>(bottle, null, null))
			{
				if (inside.IsTag(WineHelper.WINE_INGREDIENT_TAG))
				{
					count++;
				}
				yeast |= inside.IsTag(WineHelper.WINE_YEAST_TAG);
			}
			return count;
		}

		// Whether a bottle has the water fermentation needs.
		public static bool HasWater(GameItem bottle)
		{
			return WaterHelper.GetCurrentCapacityML(bottle) >= WineHelper.FERMENTATION_MIN_ML;
		}

		// What the bottle's Start button does, minus its checks. True when it started.
		public static bool Start(GameItem bottle)
		{
			WineHelper.StartFermentation(bottle);
			return bottle.GetTagReadonly(WineHelper.WINE_CONTAINER_STATE).GetInt() != 0;
		}

		// Puts a yeast packet into a bottle. False when the bottle has no room for it.
		public static bool PutIn(GameItem bottle, GameItem packet)
		{
			// TryAcceptAll returns what it could not place.
			return GraphUtils.TryAcceptAll(bottle, packet, 1) == 0;
		}

		// Yeast that makes counterfeit wine.
		public static bool IsIllegal(GameItem yeast)
		{
			return yeast.IsTag(WineHelper.WINE_YEAST_ILLEGAL_TAG);
		}

		// Starts a bottle with what the bioreactor would have given from inside it: its power, a
		// point, and counterfeit wine if it is that kind. All of it is on the bottle before the
		// start, where the game (and any mod that adds to the start) finds it.
		public static bool StartWithBioreactor(GameItem bottle, GameItem bioreactor)
		{
			int power = Power(bioreactor);
			bool scored = bottle.IsTag(WineHelper.WINE_SCORE_INT);
			bool counterfeit = IsIllegal(bioreactor) && !bottle.IsTag(WineHelper.WINE_COUNTERFEIT_TAG);
			bottle.ModifyTag(WineHelper.WINE_YEAST_POWER_INT, state => state.Enable().SetInt(power), skipValidate: true);
			bottle.ModifyTag(WineHelper.WINE_SCORE_INT, state => state.Enable().SetInt(state.GetInt() + 1), skipValidate: true);
			if (counterfeit)
			{
				bottle.EnableTag(WineHelper.WINE_COUNTERFEIT_TAG, skipValidate: true);
			}
			// The start reads these; it redraws the bottle itself.
			bottle.SyncModifiedState();
			if (Start(bottle))
			{
				return true;
			}
			bottle.ModifyTag(WineHelper.WINE_YEAST_POWER_INT, state => state.Disable(), skipValidate: true);
			bottle.ModifyTag(WineHelper.WINE_SCORE_INT, state =>
			{
				state.SetInt(state.GetInt() - 1);
				if (!scored)
				{
					state.Disable();
				}
			}, skipValidate: true);
			if (counterfeit)
			{
				bottle.DisableTag(WineHelper.WINE_COUNTERFEIT_TAG, skipValidate: true);
			}
			bottle.ValidateShapeState();
			return false;
		}

		// What other mods add to every wine's score when it starts (a brewing upgrade). Asked of the
		// game itself: an empty bottle that lies nowhere is started, and what its score has beyond
		// the game's own rules is theirs.
		public static int Bonus()
		{
			GameItem bottle = null;
			try
			{
				bottle = DirectoryMaster.Item("wine_bottle");
				int own = bottle.GetTagReadonly(WineHelper.WINE_SCORE_INT).GetInt() + WineHelper.GetWaterQualityScore(bottle);
				return Start(bottle) ? bottle.GetTagReadonly(WineHelper.WINE_SCORE_INT).GetInt() - own : 0;
			}
			catch (Exception e)
			{
				Debug.LogWarning("[Batch Wine] score bonus: " + e.Message);
				return 0;
			}
			finally
			{
				bottle?.Destroy();
			}
		}
	}

	internal sealed class Bottle
	{
		public GameItem item;

		// Berries already inside, and how many more it is to get.
		public int have;

		public int need;

		// The score without the new berries: what is inside, the water and one yeast.
		public int score;

		// Which of the dropped berries it gets, by their place in the selection.
		public readonly List<int> give = new List<int>();

		public bool planned;

		// Its place in the filling order.
		public int turn;

		// The bonus for two or more berries, once the new ones are in.
		public int Pair => (have + need >= 2) ? 1 : 0;

		public static Bottle Read(GameItem item)
		{
			Bottle bottle = new Bottle { item = item };
			bottle.score = item.GetTagReadonly(WineHelper.WINE_SCORE_INT).GetInt() + Wine.Water(item) + 1;
			foreach (GameItem inside in GraphUtils.FindAllChildrenType<GameItem>(item, null, null))
			{
				if (inside.IsTag(WineHelper.WINE_INGREDIENT_TAG))
				{
					bottle.have++;
					bottle.score += Wine.Worth(inside);
				}
			}
			return bottle;
		}
	}

	// ------------------------------------------------------------------ which berry goes where

	internal static class Plan
	{
		// Shares the berries out over the bottles, in the bottles' order. Fills Bottle.give.
		// `worths` is what each berry adds to a score.
		public static void Make(List<Bottle> bottles, int[] worths, int perBottle, bool bestMix)
		{
			List<Bottle> filling = new List<Bottle>();
			int left = worths.Length;
			foreach (Bottle bottle in bottles)
			{
				if (left <= 0)
				{
					break;
				}
				bottle.need = Math.Min(perBottle - bottle.have, left);
				if (bottle.need > 0)
				{
					left -= bottle.need;
					bottle.turn = filling.Count;
					filling.Add(bottle);
				}
			}
			if (bestMix)
			{
				Mix(filling, worths);
				return;
			}
			int next = 0;
			foreach (Bottle bottle in filling)
			{
				for (int i = 0; i < bottle.need; i++)
				{
					bottle.give.Add(next++);
				}
			}
		}

		// More points over a step than any bottle can end up with.
		private const int MAX_WASTE = 24;

		// Greedy: the highest step first, and within a step the bottles that waste nothing first,
		// the ones closest to the step leading. A bottle takes the weakest berries that fit.
		private static void Mix(List<Bottle> filling, int[] berries)
		{
			// The berries of each worth, weakest worth first.
			SortedDictionary<int, Stack<int>> stock = new SortedDictionary<int, Stack<int>>();
			// Last in the selection ends up on top, so reverse to hand them out in order.
			for (int i = berries.Length - 1; i >= 0; i--)
			{
				if (!stock.TryGetValue(berries[i], out Stack<int> pile))
				{
					stock[berries[i]] = pile = new Stack<int>();
				}
				pile.Push(i);
			}
			int[] worths = new int[stock.Count];
			stock.Keys.CopyTo(worths, 0);

			List<Bottle> order = new List<Bottle>(filling);
			order.Sort((a, b) => (a.score + a.Pair != b.score + b.Pair) ? (b.score + b.Pair).CompareTo(a.score + a.Pair) : a.turn.CompareTo(b.turn));

			int[] pick = new int[3];
			foreach (int step in Wine.STEPS)
			{
				for (int waste = 0; waste <= MAX_WASTE; waste++)
				{
					foreach (Bottle bottle in order)
					{
						if (!bottle.planned && Pick(stock, worths, bottle.need, step + waste - bottle.score - bottle.Pair, pick))
						{
							Take(stock, bottle, pick);
						}
					}
				}
			}
			// Bottles no berry can lift to the lowest step: the wine is lost either way, so they
			// get the weakest berries.
			foreach (Bottle bottle in order)
			{
				if (bottle.planned)
				{
					continue;
				}
				for (int i = 0; i < bottle.need; i++)
				{
					foreach (int worth in worths)
					{
						if (stock[worth].Count > 0)
						{
							bottle.give.Add(stock[worth].Pop());
							break;
						}
					}
				}
				bottle.planned = true;
			}
		}

		// Finds `count` berries in stock worth exactly `sum` together. Of several ways it takes the
		// one whose best berry is the weakest, to keep the strong ones for bottles that need them.
		private static bool Pick(SortedDictionary<int, Stack<int>> stock, int[] worths, int count, int sum, int[] pick)
		{
			return Search(stock, worths, worths.Length - 1, count, sum, pick, 0);
		}

		// Depth first over the worths from the highest down, taking as few of the high ones as
		// possible first. `from` is the highest worth still allowed. Writes the pick on success.
		private static bool Search(SortedDictionary<int, Stack<int>> stock, int[] worths, int from, int count, int sum, int[] pick, int at)
		{
			if (count == 0)
			{
				return sum == 0;
			}
			if (from < 0)
			{
				return false;
			}
			int worth = worths[from];
			int have = Math.Min(stock[worth].Count, count);
			for (int take = 0; take <= have; take++)
			{
				if (!Search(stock, worths, from - 1, count - take, sum - take * worth, pick, at + take))
				{
					continue;
				}
				for (int i = 0; i < take; i++)
				{
					pick[at + i] = worth;
				}
				return true;
			}
			return false;
		}

		private static void Take(SortedDictionary<int, Stack<int>> stock, Bottle bottle, int[] pick)
		{
			for (int i = 0; i < bottle.need; i++)
			{
				bottle.give.Add(stock[pick[i]].Pop());
			}
			bottle.planned = true;
		}
	}

	// ------------------------------------------------------------------ the drop

	// Item Drawer's drawers, through the delegates it offers other mods; none when it is not
	// running.
	internal static class Drawers
	{
		private static Func<GameItem, GameItem> stored;

		private static Func<GameItem, int, (GameItem item, bool stays)> withdraw;

		// Item Drawer before 0.9.13 has only take, which it has since deprecated: this goes when
		// take does.
		private static Func<GameItem, int, GameItem> take;

		public static void Find()
		{
			stored = ModHelper.Lookup<Func<GameItem, GameItem>>("item_drawer", "stored");
			withdraw = ModHelper.Lookup<Func<GameItem, int, (GameItem item, bool stays)>>("item_drawer", "withdraw");
			take = withdraw == null ? ModHelper.Lookup<Func<GameItem, int, GameItem>>("item_drawer", "take") : null;
		}

		// What a drawer holds (its unitCount is how many), or null. Read only.
		public static GameItem Stored(GameItem item)
		{
			return stored?.Invoke(item);
		}

		// One taken out, lying nowhere yet, or null. Each drop looks the drawers up again
		// (Find), so whether the drawer stays does not matter here.
		public static GameItem TakeOne(GameItem drawer)
		{
			if (withdraw != null) return withdraw(drawer, 1).item;
			return take?.Invoke(drawer, 1);
		}
	}

	// One berry or yeast packet of the selection: a selected item, one of a selected stack, or
	// one in a drawer.
	internal sealed class Unit
	{
		// The selected item or stack, or what the drawer holds (read only).
		public GameItem item;

		public GameItem drawer;

		// The item to move: the selected one, or one off the stack or out of the drawer.
		public GameItem Get()
		{
			if (drawer != null)
			{
				return Drawers.TakeOne(drawer);
			}
			if (item.parentInventory == null)
			{
				return null;
			}
			// The last of a stack moves as itself. The others are split off the way the game's
			// own drop splits a stack, which is where a stacking mod gives the new item the
			// stack's condition.
			if (item.unitCount <= 1)
			{
				return item;
			}
			return (item.MaxNumRemove() > 0) ? item.GetSplitItem(1) : null;
		}

		// One off the stack or out of the drawer that found no room goes back.
		public void Return(GameItem taken)
		{
			if (taken == null || taken == item || taken.parentInventory != null)
			{
				return;
			}
			if (drawer == null)
			{
				item.SetUnitCount(item.unitCount + taken.unitCount);
				taken.Destroy();
			}
			// TryAcceptAll returns what it could not place.
			else if (GraphUtils.TryAcceptAll(drawer, taken) > 0)
			{
				GraphUtils.EmporiumTryAdd(taken);
			}
		}
	}

	internal sealed class Job
	{
		private readonly List<Bottle> bottles = new List<Bottle>();

		private readonly List<Unit> berries = new List<Unit>();

		// Yeast in the selection: packets, and the Yeast Bioreactor.
		private readonly List<Unit> packets = new List<Unit>();

		private GameItem bioreactor;

		// A job when every selected item is a berry or yeast and the drop lands on an open wine
		// bottle.
		public static Job From(List<GameItemElement> selected)
		{
			if (selected == null || selected.Count == 0)
			{
				return null;
			}
			Job job = new Job();
			Drawers.Find();
			foreach (GameItemElement element in selected)
			{
				if (element == null || element.IsDestroyed() || !GeneralHelper.IsItemOwned(element))
				{
					return null;
				}
				GameItem inside = Drawers.Stored(element);
				if (inside != null)
				{
					List<Unit> into = Wine.IsBerry(inside) ? job.berries : (Wine.IsYeastPacket(inside) ? job.packets : null);
					if (into == null)
					{
						return null;
					}
					for (int i = 0; i < inside.unitCount; i++)
					{
						into.Add(new Unit { item = inside, drawer = element });
					}
				}
				else if (Wine.IsBioreactor(element))
				{
					// Of several the strongest, and of equals the one that makes no counterfeit wine.
					GameItem best = job.bioreactor;
					if (best == null || Wine.Power(element) > Wine.Power(best) || (Wine.Power(element) == Wine.Power(best) && Wine.IsIllegal(best)))
					{
						job.bioreactor = element;
					}
				}
				else
				{
					List<Unit> into = Wine.IsYeastPacket(element) ? job.packets : (Wine.IsBerry(element) ? job.berries : null);
					if (into == null)
					{
						return null;
					}
					// A stack counts as that many.
					for (int i = 0; i < Math.Max(element.unitCount, 1); i++)
					{
						into.Add(new Unit { item = element });
					}
				}
			}
			GameItem target = RenderHandler.RaycastElement<GameItem>(Input.mousePosition, null);
			if (!Wine.IsOpenBottle(target))
			{
				return null;
			}
			// The bottle dropped on comes first, then its neighbours in the container's order.
			job.bottles.Add(Bottle.Read(target));
			GameInventory shelf = target.parentInventory;
			if (shelf != null)
			{
				List<Bottle> others = new List<Bottle>();
				Dictionary<Bottle, int> place = new Dictionary<Bottle, int>();
				foreach (GameItem item in shelf.childItems)
				{
					if (item != target && Wine.IsOpenBottle(item))
					{
						Bottle bottle = Bottle.Read(item);
						SlotMarker slot = shelf.GetItemInventorySlot(item);
						place[bottle] = (slot != null) ? slot.index : int.MaxValue;
						others.Add(bottle);
					}
				}
				others.Sort((a, b) => place[a].CompareTo(place[b]));
				job.bottles.AddRange(others);
			}
			return job;
		}

		public void Run()
		{
			System.Diagnostics.Stopwatch watch = System.Diagnostics.Stopwatch.StartNew();
			string done = null;
			Redraw.Hold();
			try
			{
				done = Share();
			}
			finally
			{
				Redraw.Release();
				Debug.Log("[Batch Wine] " + done + " in " + watch.ElapsedMilliseconds + " ms");
			}
		}

		// What was done, for the log.
		private string Share()
		{
			int[] worths = new int[berries.Count];
			for (int i = 0; i < worths.Length; i++)
			{
				worths[i] = Wine.Worth(berries[i].item);
			}
			int bonus = (berries.Count > 0 && Settings.BestMix) ? Wine.Bonus() : 0;
			foreach (Bottle bottle in bottles)
			{
				bottle.score += bonus;
			}
			Plan.Make(bottles, worths, Settings.PerBottle, Settings.BestMix);
			int moved = 0;
			int filled = 0;
			foreach (Bottle bottle in bottles)
			{
				int before = moved;
				foreach (int which in bottle.give)
				{
					Unit unit = berries[which];
					GameItem berry = unit.Get();
					// TryAcceptAll returns what it could not place.
					if (berry != null && GraphUtils.TryAcceptAll(bottle.item, berry) == 0)
					{
						moved++;
					}
					else
					{
						unit.Return(berry);
					}
				}
				if (moved > before)
				{
					filled++;
				}
			}
			int started = (bioreactor != null || packets.Count > 0) ? Start() : 0;
			return moved + " of " + berries.Count + " berries into " + filled + " bottles, " + started + " started" + (bonus != 0 ? ", other mods add " + bonus + " to the score" : "");
		}

		// Hands the selection's yeast to every bottle that has its berries, and starts the ones
		// that also have their water. Each bottle takes one packet, with or without water, the
		// strongest first, until the packets run out. The bioreactor is never put in: it serves
		// the bottles that get no packet, and packets no stronger than it are not used.
		private int Start()
		{
			// In the selection's order within a strength.
			int weakest = (bioreactor != null) ? Wine.Power(bioreactor) : int.MinValue;
			List<Unit> stock = packets.Where(unit => Wine.Power(unit.item) > weakest).OrderByDescending(unit => Wine.Power(unit.item)).ToList();
			int started = 0;
			int next = 0;
			foreach (Bottle bottle in bottles)
			{
				if (!Wine.IsOpenBottle(bottle.item) || Wine.Berries(bottle.item, out bool yeast) < Settings.PerBottle)
				{
					continue;
				}
				if (!yeast && next < stock.Count)
				{
					GameItem packet = stock[next].Get();
					if (packet != null && Wine.PutIn(bottle.item, packet))
					{
						next++;
						yeast = true;
					}
					else
					{
						stock[next].Return(packet);
					}
				}
				if ((!yeast && bioreactor == null) || !Wine.HasWater(bottle.item))
				{
					continue;
				}
				// Yeast in the bottle does its own work.
				if (yeast ? Wine.Start(bottle.item) : Wine.StartWithBioreactor(bottle.item, bioreactor))
				{
					started++;
				}
			}
			return started;
		}
	}

	// Every change to an item (a berry in, a tag written, a packet used up) makes the game redraw
	// the whole grid the item lies in: with a hundred bottles side by side, each change redraws a
	// hundred bottles. While a job runs, such a redraw is noted instead and done once at the end,
	// in the same frame. What the game computes is unchanged; only the drawing waits.
	//
	// The two prefixes are on while the setting is (by default). Pa's optimization steps back from
	// its own redraw savings while another mod patches these methods, unless it lists this one.
	internal static class Redraw
	{
		private static readonly MethodInfo grid = AccessTools.Method(typeof(GameGridInventory), nameof(GameGridInventory.Validate), Type.EmptyTypes);

		// A storage bay's grid is not a GameGridInventory; its Validate() calls this one.
		private static readonly MethodInfo bay = AccessTools.Method(typeof(GameGridScrollableInventory), nameof(GameGridScrollableInventory.Validate), new Type[] { typeof(bool) });

		private static Harmony harmony;

		private static bool patched;

		// Null while nothing is held.
		private static HashSet<GameInventory> held;

		// Puts the prefixes on or takes them off.
		public static void Apply(bool on)
		{
			if (on == patched || grid == null || bay == null)
			{
				return;
			}
			try
			{
				if (harmony == null)
				{
					harmony = new Harmony(Mod.ID + ".redraw");
				}
				if (on)
				{
					harmony.Patch(grid, new HarmonyMethod(typeof(Redraw), nameof(GridPrefix)));
					harmony.Patch(bay, new HarmonyMethod(typeof(Redraw), nameof(BayPrefix)));
				}
				else
				{
					harmony.UnpatchAll(harmony.Id);
				}
				patched = on;
			}
			catch (Exception e)
			{
				Debug.LogWarning("[Batch Wine] redraw patches: " + e.Message);
				try
				{
					harmony?.UnpatchAll(harmony.Id);
				}
				catch (Exception)
				{
				}
				patched = false;
			}
		}

		public static void Hold()
		{
			if (patched)
			{
				held = new HashSet<GameInventory>();
			}
		}

		public static void Release()
		{
			HashSet<GameInventory> grids = held;
			held = null;
			if (grids == null)
			{
				return;
			}
			foreach (GameInventory inventory in grids)
			{
				try
				{
					inventory.Validate();
				}
				catch (Exception e)
				{
					Debug.LogException(e);
				}
			}
		}

		private static bool GridPrefix(GameGridInventory __instance)
		{
			return !Defer(__instance);
		}

		private static bool BayPrefix(GameGridScrollableInventory __instance)
		{
			return !Defer(__instance);
		}

		// True if the redraw is to wait.
		private static bool Defer(GameInventory inventory)
		{
			if (held == null)
			{
				return false;
			}
			held.Add(inventory);
			return true;
		}
	}

	internal static class Drop
	{
		// While the game's own drop runs for a job, the bottle takes none of the selection itself
		// and nothing in the selection is used on it.
		public static bool suppress;
	}

	[HarmonyPatch(typeof(ItemMultiSelectHandler), "EndGroupDrag")]
	internal static class DropPatch
	{
		private static void Prefix(List<GameItemElement> ___selectedItems, out Job __state)
		{
			__state = Mod.enabled ? Job.From(___selectedItems) : null;
			Drop.suppress = __state != null;
		}

		// The game's drop first puts the dragged berries back and clears the selection; then the
		// berries are shared out.
		private static void Finalizer(Job __state, Exception __exception)
		{
			Drop.suppress = false;
			if (__state != null && __exception == null)
			{
				__state.Run();
			}
		}
	}

	[HarmonyPatch(typeof(GameItem), "MayHaveValidInventorySlot")]
	internal static class NoSlotPatch
	{
		private static void Postfix(ref bool __result)
		{
			if (Drop.suppress)
			{
				__result = false;
			}
		}
	}

	// Other mods make the bioreactor a tool that starts the bottle it is used on.
	[HarmonyPatch(typeof(GameItem), "MayTarget")]
	internal static class NoUsePatch
	{
		[HarmonyPriority(Priority.Last)]
		private static void Postfix(ref bool __result)
		{
			if (Drop.suppress)
			{
				__result = false;
			}
		}
	}
}
