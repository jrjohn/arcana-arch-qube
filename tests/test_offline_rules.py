"""Rules 13 (cache tiers) and 15 (offline-first), without the AI stage."""
import pytest

from tests.static_rules import judge, state

REPOSITORY = """class UserRepositoryImpl(private val dao: UserDao, private val api: UserApi, private val queue: ChangeQueue) {
    private val memoryCache = mutableMapOf<String, User>()
    private val lru = LruCache<String, User>(100)
}
"""
APP = {
    "data/repository/impl/UserRepositoryImpl.kt": REPOSITORY,
    "data/local/UserDao.kt": "@Dao\ninterface UserDao\n",
    "data/remote/UserApi.kt": "interface UserApi {\n  @GET(\"users\") suspend fun users(): List<User>\n}\n",
    "data/sync/ChangeQueue.kt": "class ChangeQueue { val pendingChanges = mutableListOf<Change>() }\n",
    "sync/SyncOnReconnect.kt": "class SyncOnReconnect(cm: ConnectivityManager, m: NetworkMonitor) {\n"
                               "  init { m.status.collect { syncAll() } }\n}\n",
    "di/AppModule.kt": "class AppModule { val s = SyncOnReconnect() }\n",
    "ui/HomeActivity.kt": "class HomeActivity : ComponentActivity()\n",
}


@pytest.mark.parametrize("rule", ["cache-4layer", "offline-first"])
def test_an_offline_first_app_passes(tmp_path, rule):
    res = judge(tmp_path, rule, "android", APP)
    assert state(res) == "pass", res.violations or res.reason


@pytest.mark.parametrize("path,code,tier", [
    ("data/repository/impl/UserRepositoryImpl.kt", REPOSITORY.replace("LruCache", "Box").replace("lru", "box"),
     "LRU cache"),
    ("data/local/UserDao.kt", "interface UserDao\n", "local database")])
def test_a_missing_tier_is_named(tmp_path, path, code, tier):
    [v] = judge(tmp_path, "cache-4layer", "android", {**APP, path: code}).violations
    assert v.message.startswith(f"No {tier} ")


ONE_LRU = {**APP, "data/repository/impl/UserRepositoryImpl.kt":
           "class UserRepositoryImpl(val dao: UserDao, val api: UserApi) {\n  val cache = LruCache<String, User>(9)\n}\n"}


@pytest.mark.parametrize("readme", [
    "- **4-Layer Caching System**\n", "4-layer progressive cache (Memory → LRU → IndexedDB → API)\n",
    "3-tier cache (Memory -> LRU -> IndexedDB)\n", "Multi-Level Caching (in-memory StateFlow + LRU + disk)\n"])
def test_one_lru_is_not_the_memory_cache_the_readme_promises(tmp_path, readme):
    [v] = judge(tmp_path, "cache-4layer", "android", {**ONE_LRU, "README.md": readme}).violations
    assert "memory cache" in v.message


@pytest.mark.parametrize("readme", [
    None, "- In-memory LRU cache in front of SwiftData and the API\n",
    "| Clean Architecture | Strict four-layer separation (Presentation/Domain/Data/Core) |\n"])
def test_one_lru_is_the_memory_tier_when_nothing_else_is_promised(tmp_path, readme):
    res = judge(tmp_path, "cache-4layer", "android", ONE_LRU | ({"README.md": readme} if readme else {}))
    assert state(res) == "pass"


def test_without_a_promise_the_other_tiers_are_still_required(tmp_path):
    files = {**ONE_LRU, "data/local/UserDao.kt": "interface UserDao\n"}
    assert {"memory cache", "local database"} == {
        v.message.split(" is ")[0].removeprefix("No ")
        for v in judge(tmp_path, "cache-4layer", "android", files).violations}


def test_a_cache_no_repository_uses_does_not_count(tmp_path):
    files = {**APP, "data/repository/impl/UserRepositoryImpl.kt": REPOSITORY.replace("LruCache", "Box").replace("lru", "b"),
             "data/cache/ImageCache.kt": "class ImageCache { val lru = LruCache<String, Int>(1) }\n"}
    assert judge(tmp_path, "cache-4layer", "android", files).violations


@pytest.mark.parametrize("path,code,part", [
    ("data/sync/ChangeQueue.kt", "class ChangeQueue\n", "queue of changes"),
    ("sync/SyncOnReconnect.kt", "class SyncOnReconnect(cm: ConnectivityManager, m: NetworkMonitor)\n",
     "sync when the network returns"),
    ("di/AppModule.kt", "class AppModule\n", "network state detection")])  # built, but nothing uses it
def test_a_missing_offline_part_is_named(tmp_path, path, code, part):
    files = {**APP, "data/repository/impl/UserRepositoryImpl.kt": REPOSITORY.replace("ChangeQueue", "Changes")
             if "queue" in part else REPOSITORY, path: code}
    assert any(f"no {part}" in v.message for v in judge(tmp_path, "offline-first", "android", files).violations)


@pytest.mark.parametrize("rule", ["cache-4layer", "offline-first"])
def test_who_has_no_server_data(tmp_path, rule):
    calculator = {"ui/HomeActivity.kt": "class HomeActivity : ComponentActivity()\n"}
    assert state(judge(tmp_path / "local", rule, "android", calculator)) == "n/a"
    # the manifest asks for the network: the claim "no network" no longer holds
    manifest = {"AndroidManifest.xml": '<uses-permission android:name="android.permission.INTERNET"/>\n'}
    assert state(judge(tmp_path / "net", rule, "android", {**calculator, **manifest})) == "not evaluated"
    # network, a repository, but nothing recognised as reading data from a server
    socket = {**calculator, "data/repository/CallRepository.kt": "class CallRepository(val s: WebSocket)\n"}
    assert state(judge(tmp_path / "socket", rule, "android", socket)) == "not evaluated"
    assert state(judge(tmp_path / "server", rule, "go", {"internal/a.go": "package a\n"})) == "n/a"


def test_a_database_fetch_is_not_the_network(tmp_path):
    files = {"crates/data/src/repository/user.rs": "pub struct UserRepository;\nimpl UserRepository {\n"
             "  pub fn fetch(&self) {}\n  fn all(&self) { self.fetch(); }\n}\n"}
    assert state(judge(tmp_path, "cache-4layer", "rust-desktop", files)) == "n/a"
    script = {"data/repository/user.ts": "export class UserRepository { all() { return fetch(this.url); } }\n"}
    assert state(judge(tmp_path / "js", "cache-4layer", "react", script)) == "not evaluated"


def test_a_local_variable_does_not_lead_to_another_file(tmp_path):
    # `cache` is a local name in the repository; the file that declares a type of that name is not its cache
    files = {**APP, "data/repository/impl/UserRepositoryImpl.kt": REPOSITORY.replace("LruCache", "Box").replace("lru", "b")
             + "enum class State\n"}
    for n in range(6):  # six files with their own State: the name leads nowhere
        files[f"feature{n}/F{n}.kt"] = "enum class State\nclass F%d { val lru = LruCache<Int, Int>(1) }\n" % n
    [v] = judge(tmp_path, "cache-4layer", "android", files).violations
    assert "LRU cache" in v.message


@pytest.mark.parametrize("link", [
    {"data/local/Store.kt": "class RoomStore(private val x: Int) : LocalSource { val db = Room.databaseBuilder() }\n"},
    {"data/local/Store.kt": "class RoomStore { val db = Room.databaseBuilder() }\n",
     "di/DataModule.kt": "class DataModule { fun local(store: RoomStore): LocalSource = store }\n"}])
def test_an_interface_leads_to_its_implementation(tmp_path, link):
    files = {**APP, "data/repository/impl/UserRepositoryImpl.kt": REPOSITORY.replace("UserDao", "LocalSource"),
             "data/local/UserDao.kt": "interface UserDao\n", "domain/LocalSource.kt": "interface LocalSource\n"}
    assert judge(tmp_path / "unlinked", "cache-4layer", "android", files).violations
    assert state(judge(tmp_path / "linked", "cache-4layer", "android", {**files, **link})) == "pass"
