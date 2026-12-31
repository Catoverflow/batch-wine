#!/usr/bin/env python3
"""Publishes the mod to the Steam Workshop through Steam's own API.

Unlike steamcmd's workshop_build_item, this can set the item's tags. It needs the Steam client
running and logged in with an account that owns the game, and a 64-bit libsteam_api.so, which
most Linux games on Steam ship (one is picked from the Steam library; STEAM_API_LIB overrides).

    ./workshop.py --check                  talk to Steam, upload nothing
    ./workshop.py "what changed"           build and upload; a new item starts hidden
    ./workshop.py --public "what changed"  same, and make the item public
    ./workshop.py --tags-only              only set the tags of the existing item
    ./workshop.py --content-only "note"    only the mod's files; preview, tags and text stay as on Steam
    ./workshop.py --content-only --zh "说明" "note"   same, with the change note in Simplified Chinese too
    ./workshop.py --text-only              only the title and description below, in both languages
    ./workshop.py --content-only --text-only "note"   the mod's files and the text, in one go
    ./workshop.py --text --gallery "what changed"     everything: files, thumbnail, tags, text, gallery picture
    ./workshop.py --gallery                only put demo.gif at the front of the item's image gallery

The first upload creates the item and stores its id in workshop_id; later runs update it.
Title and description, English and Simplified Chinese, are sent when the item is created, and
afterwards only with --text or --text-only, so edits made on the item's Steam page are kept.

Two pictures, both optional: preview.png is the item's thumbnail on the Workshop (and in the
game's mod list), demo.gif is the first picture in the gallery on the item's page. The gallery
picture is sent when the item is created, and afterwards only with --gallery. Both have to be
under 1 MB.

Every upload of the mod's files is marked as valid for all the game's branches (BRANCHES below).
The game's Workshop keeps a version of an item per game branch: once an upload names a range,
players on a branch in it stay on that upload until a later one names their branch as well.
"""

import argparse
import ctypes
import glob
import os
import subprocess
import sys
import time

APP_ID = 4348910
# The game branches an upload is for, oldest and newest in the game's branch order
# (public, archive_101, open_beta on 2026-12-30); "" = no limit at that end.
BRANCHES = ("", "open_beta")
TITLE = "Batch Wine"
DESCRIPTION = (
    "Winemaking in batches. Select yeast and BloomBerries together and drop them on a Wine Bottle. All bottles in the same container get their berries, and every bottle with enough berries and water starts fermenting.\n"
    "\n"
    "Water, yeast and berries all [url=https://wikily.gg/probably-stolen/wine]affect a wine's quality[/url]. [b]Best mix[/b] picks the berries for each bottle to reach the highest quality it can.\n"
    "For example, two Small and two Normal BloomBerries with pure water and yeast make one Master Vintage and one Reserve when bottled by kind, but two Master Vintage when mixed.\n"
    "\n"
    "Berries per bottle (1 to 3) and Best mix are in the mod settings. Try [url=https://steamcommunity.com/sharedfiles/filedetails/?id=3829069448]Better Water Bottler[/url] to print wine bottles and  [url=https://steamcommunity.com/sharedfiles/filedetails/?id=3829957165]Pen's QoL Tweaks[/url] to add water to bottles in batch.\n"
    "\n"
    "[h2]Mod combo[/h2]\n"
    "[img]https://images.steamusercontent.com/ugc/16419410518899693070/F14BEBC0BC8E25C5FB379D23999BCDD115DC7C14/[/img]\n"
    "112 wine bottles at once:\n"
    "- Printed with [url=https://steamcommunity.com/sharedfiles/filedetails/?id=3829069448]水瓶打印机增强[/url] (better bottle printer).\n"
    "- Filled by box-select with the equipped tank of [url=https://steamcommunity.com/sharedfiles/filedetails/?id=3843373378]Wild's Network Expanded[/url] ([url=https://steamcommunity.com/sharedfiles/filedetails/?id=3829957165]Pen's QoL[/url]).\n"
    "- Merge berries from 2 [url=https://steamcommunity.com/sharedfiles/filedetails/?id=3849397295]drawers[/url] and allocate in the best mix by Batch Wine.\n"
    "Berry pictures: [url=https://steamcommunity.com/sharedfiles/filedetails/?id=3841981172]更好的荧光梅显示[/url]. Wine score and time in the tooltip: [url=https://steamcommunity.com/sharedfiles/filedetails/?id=3828868413]Item Details[/url].\n"
    "\n"
    "Also compatible with [url=https://steamcommunity.com/sharedfiles/filedetails/?id=3852022040]Automated Hydroponic Machine[/url]\n"
    "\n"
    "Source code: [url=https://github.com/Catoverflow/batch-wine]GitHub[/url]"
)
# What Steam shows to people who use it in Simplified Chinese; sent together with the text above.
TITLE_ZH = "批量酿酒"
DESCRIPTION_ZH = (
    "同时选中酵母和莓果并拖动到一个酒瓶上，就可以给同容器的所有酒瓶添加莓果，材料够的酒瓶会直接开始发酵。支持普通酵母和酵母生物反应器。\n"
    "\n"
    "水，酵母和莓果都会[url=https://wikily.gg/probably-stolen/wine]影响酒的品质[/url]，[b]最优搭配[/b]功能（默认开启）会为每个酒瓶挑莓果来尽可能达到更高的品质。\n"
    "例如两个荧光莓（小）和两个荧光莓（普通）加优质水和酵母可以分别酿出最高档和次高档的酒，但是混合封装可以酿出两瓶最高档的酒。\n"
    "\n"
    "每瓶莓果数（1到3）和最优搭配可以在mod设置里调整。推荐用[url=https://steamcommunity.com/sharedfiles/filedetails/?id=3829069448]水瓶打印机增强[/url]来批量生产酒瓶，和[url=https://steamcommunity.com/sharedfiles/filedetails/?id=3829957165]Pen的便利性优化[/url]一起使用，可以给酒瓶批量加水。\n"
    "\n"
    "[h2]与其他模组联动[/h2]\n"
    "[img]https://images.steamusercontent.com/ugc/16419410518899693070/F14BEBC0BC8E25C5FB379D23999BCDD115DC7C14/[/img]\n"
    "简单制作一批112荧光莓果酿：\n"
    "- [url=https://steamcommunity.com/sharedfiles/filedetails/?id=3829069448]水瓶打印机增强[/url]打印酒瓶。\n"
    "- 装备[url=https://steamcommunity.com/sharedfiles/filedetails/?id=3843373378]王尔德的人脉进阶[/url]的200L工业蓄水罐，框选灌水（[url=https://steamcommunity.com/sharedfiles/filedetails/?id=3829957165]Pen的便利性优化[/url]）。\n"
    "- 批量酿酒把两[url=https://steamcommunity.com/sharedfiles/filedetails/?id=3849397295]抽屉[/url]浆果按最优搭配分给每个瓶子。\n"
    "荧光莓图片：[url=https://steamcommunity.com/sharedfiles/filedetails/?id=3841981172]更好的荧光梅显示[/url]；果酿评分和发酵时间：[url=https://steamcommunity.com/sharedfiles/filedetails/?id=3828868413]物品详情[/url]。\n"
    "\n"
    "兼容[url=https://steamcommunity.com/sharedfiles/filedetails/?id=3852022040]全自动水培机[/url]\n"
    "\n"
    "源码：[url=https://github.com/Catoverflow/batch-wine]GitHub[/url]"
)
# Sent as the item's whole tag list on every upload.
TAGS = ["QoL", "Quality of Life", "Utilities"]

HERE = os.path.dirname(os.path.abspath(__file__))
CONTENT = os.path.join(HERE, "dist", "BerryBottler")
PREVIEW = os.path.join(HERE, "preview.png")
GALLERY = os.path.join(HERE, "demo.gif")
ID_FILE = os.path.join(HERE, "workshop_id")

VISIBILITY = {"public": 0, "friends": 1, "hidden": 2}
CREATE_ITEM_RESULT = 3403
SUBMIT_ITEM_UPDATE_RESULT = 3404
QUERY_COMPLETED = 3401
PREVIEW_TYPE_IMAGE = 0
RESULT_NAMES = {
    1: "OK", 2: "Fail", 8: "InvalidParam", 9: "FileNotFound", 15: "AccessDenied", 16: "Timeout",
    17: "Banned", 21: "NotLoggedOn", 24: "InsufficientPrivilege", 25: "LimitExceeded",
    33: "DuplicateName", 54: "LockingFailed",
}
UPDATE_STATUS = {1: "preparing config", 2: "preparing content", 3: "uploading content",
                 4: "uploading preview", 5: "committing changes"}
NEEDED = ["SteamAPI_ISteamUGC_SetRequiredGameVersions", "SteamAPI_RunCallbacks", "SteamAPI_Shutdown", "SteamAPI_ISteamUGC_CreateItem",
          "SteamAPI_ISteamUGC_StartItemUpdate", "SteamAPI_ISteamUGC_SetItemTags",
          "SteamAPI_ISteamUGC_SubmitItemUpdate", "SteamAPI_ISteamUtils_IsAPICallCompleted",
          "SteamAPI_ISteamUtils_GetAPICallResult", "SteamAPI_ISteamUGC_AddItemPreviewFile",
          "SteamAPI_ISteamUGC_UpdateItemPreviewFile", "SteamAPI_ISteamUGC_CreateQueryUGCDetailsRequest",
          "SteamAPI_ISteamUGC_SetReturnAdditionalPreviews", "SteamAPI_ISteamUGC_SendQueryUGCRequest",
          "SteamAPI_ISteamUGC_GetQueryUGCNumAdditionalPreviews", "SteamAPI_ISteamUGC_ReleaseQueryUGCRequest"]


# Steam's structures are packed to 4 bytes on Linux.
class StringArray(ctypes.Structure):
    _pack_ = 4
    _layout_ = "ms"
    _fields_ = [("strings", ctypes.POINTER(ctypes.c_char_p)), ("count", ctypes.c_int32)]


class CreateItemResult(ctypes.Structure):
    _pack_ = 4
    _layout_ = "ms"
    _fields_ = [("result", ctypes.c_int32), ("file_id", ctypes.c_uint64), ("needs_agreement", ctypes.c_bool)]


class SubmitItemUpdateResult(ctypes.Structure):
    _pack_ = 4
    _layout_ = "ms"
    _fields_ = [("result", ctypes.c_int32), ("needs_agreement", ctypes.c_bool), ("file_id", ctypes.c_uint64)]


class QueryCompleted(ctypes.Structure):
    _pack_ = 4
    _layout_ = "ms"
    _fields_ = [("handle", ctypes.c_uint64), ("result", ctypes.c_int32), ("returned", ctypes.c_uint32),
                ("matching", ctypes.c_uint32), ("cached", ctypes.c_bool), ("cursor", ctypes.c_char * 256)]


def fail(message):
    print("error: " + message, file=sys.stderr)
    sys.exit(1)


def load_library():
    """The newest 64-bit libsteam_api.so that has everything this script calls."""
    candidates = []
    if os.environ.get("STEAM_API_LIB"):
        candidates.append(os.environ["STEAM_API_LIB"])
    else:
        common = os.path.expanduser("~/.local/share/Steam/steamapps/common")
        candidates += sorted(glob.glob(os.path.join(common, "**", "libsteam_api.so"), recursive=True))
    best = None
    for path in candidates:
        try:
            lib = ctypes.CDLL(path)
        except OSError:
            continue  # 32-bit copy, or not loadable
        if not all(hasattr(lib, name) for name in NEEDED) or not interface(lib, "SteamUtils"):
            continue
        version = interface_version(lib, "SteamUGC")
        if version and (best is None or version > best[0]):
            best = (version, lib, path)
    if best is None:
        fail("no usable 64-bit libsteam_api.so found; set STEAM_API_LIB to one")
    return best[1], best[2]


def interface_version(lib, name):
    """The newest version of an interface the library exports, e.g. 21 for SteamAPI_SteamUGC_v021."""
    for version in range(40, 0, -1):
        if hasattr(lib, "SteamAPI_%s_v%03d" % (name, version)):
            return version
    return 0


def interface(lib, name):
    version = interface_version(lib, name)
    if not version:
        return None
    accessor = getattr(lib, "SteamAPI_%s_v%03d" % (name, version))
    accessor.restype = ctypes.c_void_p
    accessor.argtypes = []
    return accessor


def declare(lib):
    p, u32, u64, text = ctypes.c_void_p, ctypes.c_uint32, ctypes.c_uint64, ctypes.c_char_p
    lib.SteamAPI_RunCallbacks.restype = None
    lib.SteamAPI_Shutdown.restype = None
    lib.SteamAPI_ISteamUGC_CreateItem.restype = u64
    lib.SteamAPI_ISteamUGC_CreateItem.argtypes = [p, u32, ctypes.c_int]
    lib.SteamAPI_ISteamUGC_StartItemUpdate.restype = u64
    lib.SteamAPI_ISteamUGC_StartItemUpdate.argtypes = [p, u32, u64]
    lib.SteamAPI_ISteamUGC_SetRequiredGameVersions.restype = ctypes.c_bool
    lib.SteamAPI_ISteamUGC_SetRequiredGameVersions.argtypes = [p, u64, text, text]
    for name in ("Title", "Description", "Content", "Preview"):
        setter = getattr(lib, "SteamAPI_ISteamUGC_SetItem" + name)
        setter.restype = ctypes.c_bool
        setter.argtypes = [p, u64, text]
    lib.SteamAPI_ISteamUGC_SetItemUpdateLanguage.restype = ctypes.c_bool
    lib.SteamAPI_ISteamUGC_SetItemUpdateLanguage.argtypes = [p, u64, text]
    lib.SteamAPI_ISteamUGC_SetItemVisibility.restype = ctypes.c_bool
    lib.SteamAPI_ISteamUGC_SetItemVisibility.argtypes = [p, u64, ctypes.c_int]
    # Newer libraries take a fourth "allow admin tags" flag; older ones ignore the extra argument.
    lib.SteamAPI_ISteamUGC_SetItemTags.restype = ctypes.c_bool
    lib.SteamAPI_ISteamUGC_SetItemTags.argtypes = [p, u64, ctypes.POINTER(StringArray), ctypes.c_bool]
    lib.SteamAPI_ISteamUGC_SubmitItemUpdate.restype = u64
    lib.SteamAPI_ISteamUGC_SubmitItemUpdate.argtypes = [p, u64, text]
    lib.SteamAPI_ISteamUGC_GetItemUpdateProgress.restype = ctypes.c_int
    lib.SteamAPI_ISteamUGC_GetItemUpdateProgress.argtypes = [p, u64, ctypes.POINTER(u64), ctypes.POINTER(u64)]
    lib.SteamAPI_ISteamUGC_AddItemPreviewFile.restype = ctypes.c_bool
    lib.SteamAPI_ISteamUGC_AddItemPreviewFile.argtypes = [p, u64, text, ctypes.c_int]
    lib.SteamAPI_ISteamUGC_UpdateItemPreviewFile.restype = ctypes.c_bool
    lib.SteamAPI_ISteamUGC_UpdateItemPreviewFile.argtypes = [p, u64, u32, text]
    lib.SteamAPI_ISteamUGC_CreateQueryUGCDetailsRequest.restype = u64
    lib.SteamAPI_ISteamUGC_CreateQueryUGCDetailsRequest.argtypes = [p, ctypes.POINTER(u64), u32]
    lib.SteamAPI_ISteamUGC_SetReturnAdditionalPreviews.restype = ctypes.c_bool
    lib.SteamAPI_ISteamUGC_SetReturnAdditionalPreviews.argtypes = [p, u64, ctypes.c_bool]
    lib.SteamAPI_ISteamUGC_SendQueryUGCRequest.restype = u64
    lib.SteamAPI_ISteamUGC_SendQueryUGCRequest.argtypes = [p, u64]
    lib.SteamAPI_ISteamUGC_GetQueryUGCNumAdditionalPreviews.restype = u32
    lib.SteamAPI_ISteamUGC_GetQueryUGCNumAdditionalPreviews.argtypes = [p, u64, u32]
    lib.SteamAPI_ISteamUGC_ReleaseQueryUGCRequest.restype = ctypes.c_bool
    lib.SteamAPI_ISteamUGC_ReleaseQueryUGCRequest.argtypes = [p, u64]
    lib.SteamAPI_ISteamUtils_IsAPICallCompleted.restype = ctypes.c_bool
    lib.SteamAPI_ISteamUtils_IsAPICallCompleted.argtypes = [p, u64, ctypes.POINTER(ctypes.c_bool)]
    lib.SteamAPI_ISteamUtils_GetAPICallResult.restype = ctypes.c_bool
    lib.SteamAPI_ISteamUtils_GetAPICallResult.argtypes = [p, u64, p, ctypes.c_int, ctypes.c_int, ctypes.POINTER(ctypes.c_bool)]


def start_steam(lib):
    os.environ["SteamAppId"] = str(APP_ID)
    os.environ["SteamGameId"] = str(APP_ID)
    if hasattr(lib, "SteamAPI_InitFlat"):
        message = ctypes.create_string_buffer(1024)
        lib.SteamAPI_InitFlat.restype = ctypes.c_int
        ok = lib.SteamAPI_InitFlat(message) == 0
        detail = message.value.decode("utf-8", "replace")
    else:
        init = getattr(lib, "SteamAPI_InitSafe", None) or lib.SteamAPI_Init
        init.restype = ctypes.c_bool
        ok, detail = bool(init()), ""
    if not ok:
        fail("could not connect to Steam (%s). Is the Steam client running and logged in, "
             "and does the account own the game?" % (detail or "no detail given"))


def wait_for_logon(lib, seconds=30):
    """Right after connecting, Steam can still report the user as not logged on for a moment,
    and uploads sent in that window are refused. Runs callbacks until it says otherwise."""
    accessor = interface(lib, "SteamUser")
    logged_on = getattr(lib, "SteamAPI_ISteamUser_BLoggedOn", None)
    if accessor is None or logged_on is None:
        time.sleep(2)
        return
    logged_on.restype = ctypes.c_bool
    logged_on.argtypes = [ctypes.c_void_p]
    user = accessor()
    deadline = time.time() + seconds
    while time.time() < deadline:
        lib.SteamAPI_RunCallbacks()
        if user and logged_on(user):
            return
        time.sleep(0.1)
    fail("the Steam client is running but not connected to Steam. Logging in with steamcmd "
         "replaces the client's session and leaves it offline; choose Steam > Go Online "
         "(or restart Steam) and run this again.")


def pump(lib, seconds):
    deadline = time.time() + seconds
    while time.time() < deadline:
        lib.SteamAPI_RunCallbacks()
        time.sleep(0.1)


def wait(lib, utils, call, result, callback_id, progress=None):
    """Runs Steam's callbacks until the call finishes, then reads its result structure."""
    failed = ctypes.c_bool(False)
    deadline = time.time() + 1800
    last = None
    while not lib.SteamAPI_ISteamUtils_IsAPICallCompleted(utils, call, ctypes.byref(failed)):
        if time.time() > deadline:
            fail("Steam did not answer within 30 minutes")
        if progress is not None:
            status = progress()
            if status != last and status:
                print("  " + status)
                last = status
        lib.SteamAPI_RunCallbacks()
        time.sleep(0.1)
    size = ctypes.sizeof(result)
    if not lib.SteamAPI_ISteamUtils_GetAPICallResult(utils, call, ctypes.byref(result), size, callback_id, ctypes.byref(failed)) or failed.value:
        fail("Steam reported that the request failed before giving a result")
    return result


def result_name(code):
    return "%d (%s)" % (code, RESULT_NAMES.get(code, "see EResult in the Steamworks documentation"))


def gallery_size(lib, ugc, utils, item):
    """How many pictures the item's gallery has on Steam (the thumbnail is not one of them)."""
    ids = (ctypes.c_uint64 * 1)(item)
    query = lib.SteamAPI_ISteamUGC_CreateQueryUGCDetailsRequest(ugc, ids, 1)
    try:
        lib.SteamAPI_ISteamUGC_SetReturnAdditionalPreviews(ugc, query, True)
        call = lib.SteamAPI_ISteamUGC_SendQueryUGCRequest(ugc, query)
        done = wait(lib, utils, call, QueryCompleted(), QUERY_COMPLETED)
        if done.result != 1 or done.returned < 1:
            fail("could not read the item from Steam: " + result_name(done.result))
        return lib.SteamAPI_ISteamUGC_GetQueryUGCNumAdditionalPreviews(ugc, query, 0)
    finally:
        lib.SteamAPI_ISteamUGC_ReleaseQueryUGCRequest(ugc, query)


def game_running():
    try:
        return subprocess.run(["pgrep", "-f", "Probably Stolen.exe"], stdout=subprocess.DEVNULL).returncode == 0
    except OSError:
        return False


def read_id():
    try:
        return int(open(ID_FILE).read().strip() or "0")
    except (OSError, ValueError):
        return 0


def main():
    parser = argparse.ArgumentParser(description="Publish the mod to the Steam Workshop.")
    parser.add_argument("note", nargs="?", default="", help="change note shown on the item's page")
    parser.add_argument("--zh", metavar="NOTE", default="",
                        help="the change note in Simplified Chinese; the other note is then shown for every other language")
    parser.add_argument("--check", action="store_true", help="connect to Steam and stop; nothing is uploaded")
    parser.add_argument("--tags-only", action="store_true", help="only set the tags of the existing item")
    parser.add_argument("--text", action="store_true", help="also send the title and description")
    parser.add_argument("--text-only", action="store_true",
                        help="send only the title and description, English and Simplified Chinese; nothing is built or uploaded")
    parser.add_argument("--content-only", action="store_true",
                        help="send only the mod's files and the change note; leave the preview, tags, text and visibility as they are on Steam")
    parser.add_argument("--gallery", action="store_true",
                        help="only put demo.gif at the front of the existing item's image gallery, replacing the picture that is there")
    group = parser.add_mutually_exclusive_group()
    for name in VISIBILITY:
        group.add_argument("--" + name, dest="visibility", action="store_const", const=name)
    args = parser.parse_args()
    if args.zh and not args.note:
        fail("--zh is the Chinese change note; give the English one as well")

    lib, path = load_library()
    declare(lib)
    print("Steam API library: " + path)
    item = read_id()
    if args.content_only and (not item or args.tags_only or args.text or args.visibility or args.gallery):
        fail("--content-only updates an existing item and takes no other option but --text-only")
    if args.gallery and (not item or args.tags_only or args.visibility):
        fail("--gallery updates an existing item and takes no other option but --text")
    if args.text_only and (not item or args.tags_only or args.text or args.visibility or args.gallery):
        fail("--text-only updates an existing item and takes no other option but --content-only")
    if args.gallery and not os.path.isfile(GALLERY):
        fail("no picture at " + GALLERY)
    # Steam answers LimitExceeded to an update that carries a picture of 1 MB or more.
    for picture in (PREVIEW, GALLERY):
        if os.path.isfile(picture) and os.path.getsize(picture) >= 1000000:
            fail("%s is %d bytes; Steam takes pictures under 1 MB" % (os.path.basename(picture), os.path.getsize(picture)))
    if args.tags_only and not item:
        fail("--tags-only needs an existing item; put its id in " + ID_FILE)
    if not args.check and not args.tags_only and (args.text or not args.gallery) and (args.content_only or not args.text_only):
        subprocess.run([os.path.join(HERE, "build.sh")], check=True)

    # This script connects to Steam as the game. Done while the game itself runs, Steam sees a
    # second session start and end and asks about Steam Cloud conflicts on the save files.
    if game_running() and not os.environ.get("ALLOW_GAME_RUNNING"):
        fail("the game is running; close it first (connecting to Steam as the game while it runs "
             "makes Steam report cloud save conflicts). Set ALLOW_GAME_RUNNING=1 to go ahead anyway.")

    start_steam(lib)
    try:
        ugc = interface(lib, "SteamUGC")()
        utils = interface(lib, "SteamUtils")()
        if not ugc or not utils:
            fail("Steam did not provide its Workshop interface")
        wait_for_logon(lib)
        if args.check:
            print("Connected to Steam and logged on. Item id: %s. Tags that would be set: %s" % (item or "none yet", ", ".join(TAGS)))
            if item:
                print("Gallery pictures on Steam: %d" % gallery_size(lib, ugc, utils, item))
            return

        created = False
        if not item:
            print("Creating a new Workshop item...")
            call = lib.SteamAPI_ISteamUGC_CreateItem(ugc, APP_ID, 0)
            made = wait(lib, utils, call, CreateItemResult(), CREATE_ITEM_RESULT)
            if made.result != 1:
                fail("Steam refused to create the item: " + result_name(made.result))
            item, created = made.file_id, True
            with open(ID_FILE, "w") as f:
                f.write("%d\n" % item)
            print("Created item %d (saved to workshop_id)" % item)

        strings = (ctypes.c_char_p * len(TAGS))(*[tag.encode("utf-8") for tag in TAGS])
        tags = StringArray(strings, len(TAGS))
        visibility = args.visibility or ("hidden" if created else None)
        replace_gallery = args.gallery and gallery_size(lib, ugc, utils, item) > 0

        def progress_of(handle):
            def progress():
                done, total = ctypes.c_uint64(0), ctypes.c_uint64(0)
                status = lib.SteamAPI_ISteamUGC_GetItemUpdateProgress(ugc, handle, ctypes.byref(done), ctypes.byref(total))
                return UPDATE_STATUS.get(status)
            return progress

        content_sent = []

        def set_content(handle):
            lib.SteamAPI_ISteamUGC_SetItemContent(ugc, handle, CONTENT.encode("utf-8"))
            # Steam applies the range only together with new content.
            if not lib.SteamAPI_ISteamUGC_SetRequiredGameVersions(ugc, handle, BRANCHES[0].encode("utf-8"), BRANCHES[1].encode("utf-8")):
                fail("Steam rejected the game branch range '%s' to '%s'" % BRANCHES)
            content_sent.append(True)

        def submit():
            handle = lib.SteamAPI_ISteamUGC_StartItemUpdate(ugc, APP_ID, item)
            sent = []
            if args.content_only:
                set_content(handle)
                if args.text_only:
                    lib.SteamAPI_ISteamUGC_SetItemTitle(ugc, handle, TITLE.encode("utf-8"))
                    lib.SteamAPI_ISteamUGC_SetItemDescription(ugc, handle, DESCRIPTION.encode("utf-8"))
                print("Uploading: content" + (", title and description" if args.text_only else " only"))
                call = lib.SteamAPI_ISteamUGC_SubmitItemUpdate(ugc, handle, args.note.encode("utf-8"))
                return wait(lib, utils, call, SubmitItemUpdateResult(), SUBMIT_ITEM_UPDATE_RESULT, progress_of(handle))
            if args.text_only:
                lib.SteamAPI_ISteamUGC_SetItemTitle(ugc, handle, TITLE.encode("utf-8"))
                lib.SteamAPI_ISteamUGC_SetItemDescription(ugc, handle, DESCRIPTION.encode("utf-8"))
                print("Uploading: title and description only")
                call = lib.SteamAPI_ISteamUGC_SubmitItemUpdate(ugc, handle, b"")
                return wait(lib, utils, call, SubmitItemUpdateResult(), SUBMIT_ITEM_UPDATE_RESULT, progress_of(handle))
            if args.gallery and not args.text:
                if replace_gallery:
                    ok = lib.SteamAPI_ISteamUGC_UpdateItemPreviewFile(ugc, handle, 0, GALLERY.encode("utf-8"))
                else:
                    ok = lib.SteamAPI_ISteamUGC_AddItemPreviewFile(ugc, handle, GALLERY.encode("utf-8"), PREVIEW_TYPE_IMAGE)
                if not ok:
                    fail("Steam rejected the gallery picture")
                print("Uploading: gallery picture (%s)" % ("replacing the first one" if replace_gallery else "added"))
                call = lib.SteamAPI_ISteamUGC_SubmitItemUpdate(ugc, handle, b"")
                return wait(lib, utils, call, SubmitItemUpdateResult(), SUBMIT_ITEM_UPDATE_RESULT, progress_of(handle))
            if not args.tags_only:
                if created or args.text:
                    lib.SteamAPI_ISteamUGC_SetItemTitle(ugc, handle, TITLE.encode("utf-8"))
                    lib.SteamAPI_ISteamUGC_SetItemDescription(ugc, handle, DESCRIPTION.encode("utf-8"))
                    sent.append("title and description")
                set_content(handle)
                sent.append("content")
                if os.path.isfile(PREVIEW):
                    lib.SteamAPI_ISteamUGC_SetItemPreview(ugc, handle, PREVIEW.encode("utf-8"))
                    sent.append("preview image")
                if created and os.path.isfile(GALLERY):
                    if lib.SteamAPI_ISteamUGC_AddItemPreviewFile(ugc, handle, GALLERY.encode("utf-8"), PREVIEW_TYPE_IMAGE):
                        sent.append("gallery picture")
                if args.gallery and not created:
                    if replace_gallery:
                        ok = lib.SteamAPI_ISteamUGC_UpdateItemPreviewFile(ugc, handle, 0, GALLERY.encode("utf-8"))
                    else:
                        ok = lib.SteamAPI_ISteamUGC_AddItemPreviewFile(ugc, handle, GALLERY.encode("utf-8"), PREVIEW_TYPE_IMAGE)
                    if not ok:
                        fail("Steam rejected the gallery picture")
                    sent.append("gallery picture (%s)" % ("replacing the first one" if replace_gallery else "added"))
                if visibility:
                    lib.SteamAPI_ISteamUGC_SetItemVisibility(ugc, handle, VISIBILITY[visibility])
                    sent.append("visibility " + visibility)
            if not lib.SteamAPI_ISteamUGC_SetItemTags(ugc, handle, ctypes.byref(tags), False):
                fail("Steam rejected the tag list: " + ", ".join(TAGS))
            sent.append("tags " + ", ".join(TAGS))
            print("Uploading: " + "; ".join(sent))
            call = lib.SteamAPI_ISteamUGC_SubmitItemUpdate(ugc, handle, args.note.encode("utf-8"))
            return wait(lib, utils, call, SubmitItemUpdateResult(), SUBMIT_ITEM_UPDATE_RESULT, progress_of(handle))

        outcome = submit()
        for _ in range(2):
            if outcome.result != 21:
                break
            # NotLoggedOn: this connection was not ready yet. Give it a moment and send it again.
            print("  Steam was not ready (NotLoggedOn); trying again in a few seconds")
            pump(lib, 5)
            outcome = submit()
        if outcome.result == 16:
            # Seen 2026-12-30: Steam answered Timeout while committing, and the update was there.
            fail("Steam answered Timeout. The update may have gone through all the same: look at the item's "
                 "change notes before sending anything again.")
        if outcome.result != 1:
            fail("Steam refused the update: " + result_name(outcome.result))
        if (created or args.text or args.text_only) and not args.tags_only:
            # An update carries text for one language; the one above was the item's main (English) text.
            handle = lib.SteamAPI_ISteamUGC_StartItemUpdate(ugc, APP_ID, item)
            lib.SteamAPI_ISteamUGC_SetItemUpdateLanguage(ugc, handle, b"schinese")
            lib.SteamAPI_ISteamUGC_SetItemTitle(ugc, handle, TITLE_ZH.encode("utf-8"))
            lib.SteamAPI_ISteamUGC_SetItemDescription(ugc, handle, DESCRIPTION_ZH.encode("utf-8"))
            print("Uploading: Simplified Chinese title and description")
            call = lib.SteamAPI_ISteamUGC_SubmitItemUpdate(ugc, handle, b"")
            chinese = wait(lib, utils, call, SubmitItemUpdateResult(), SUBMIT_ITEM_UPDATE_RESULT, progress_of(handle))
            if chinese.result != 1:
                fail("Steam refused the Chinese text: " + result_name(chinese.result))
        if args.zh and content_sent:
            # Steam keeps a change note per language; the one above was the English one.
            handle = lib.SteamAPI_ISteamUGC_StartItemUpdate(ugc, APP_ID, item)
            lib.SteamAPI_ISteamUGC_SetItemUpdateLanguage(ugc, handle, b"schinese")
            print("Uploading: Simplified Chinese change note")
            call = lib.SteamAPI_ISteamUGC_SubmitItemUpdate(ugc, handle, args.zh.encode("utf-8"))
            noted = wait(lib, utils, call, SubmitItemUpdateResult(), SUBMIT_ITEM_UPDATE_RESULT)
            if noted.result != 1:
                fail("Steam refused the Chinese change note: " + result_name(noted.result))
        print("Done: https://steamcommunity.com/sharedfiles/filedetails/?id=%d" % item)
        if outcome.needs_agreement:
            print("The item stays hidden from others until you accept the Workshop agreement: "
                  "https://steamcommunity.com/sharedfiles/workshoplegalagreement")
    finally:
        lib.SteamAPI_Shutdown()


if __name__ == "__main__":
    main()
