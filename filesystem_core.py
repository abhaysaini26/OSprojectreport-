from __future__ import annotations
import random
import copy
from datetime import datetime
from typing import List, Dict, Optional
import hashlib


class Block:
    """
    Represents a single disk block.
    """
    def __init__(self, block_id: int):
        self.id: int = block_id
        self.used: bool = False
        self.corrupted: bool = False      # temporary logical corruption
        self.bad: bool = False            # permanent bad sector
        self.file_name: Optional[str] = None

    def __repr__(self):
        return f"<Block id={self.id} used={self.used} bad={self.bad} corrupted={self.corrupted} file={self.file_name}>"


class VirtualFile:
    """
    Metadata for a file in the virtual file system.
    """
    def __init__(self, name: str, size_blocks: int, file_type: str = "txt"):
        self.name: str = name
        self.size_blocks: int = size_blocks
        self.file_type: str = file_type
        self.blocks: List[int] = []
        self.created_at: datetime = datetime.now()
        self.last_access: datetime = datetime.now()
        self.read_count: int = 0
        self.recovered_state: str = "healthy"   # healthy / partial / lost
        self.checksum: str = ""
        self.generate_checksum()

    @property
    def is_fragmented(self) -> bool:
        if len(self.blocks) <= 1:
            return False
        sorted_blocks = sorted(self.blocks)
        for i in range(1, len(sorted_blocks)):
            if sorted_blocks[i] != sorted_blocks[i - 1] + 1:
                return True
        return False

    def generate_checksum(self):
        """
        Simulated checksum based on file metadata.
        """
        data = f"{self.name}{self.size_blocks}{self.created_at.timestamp()}".encode()
        self.checksum = hashlib.md5(data).hexdigest()

    def verify_checksum(self) -> bool:
        """
        Verify checksum (will fail if metadata was changed unexpectedly).
        """
        data = f"{self.name}{self.size_blocks}{self.created_at.timestamp()}".encode()
        return self.checksum == hashlib.md5(data).hexdigest()


class Directory:
    """
    Simple single-level directory (root).
    Can be extended into tree if needed.
    """
    def __init__(self, name: str = "root"):
        self.name: str = name
        self.files: Dict[str, VirtualFile] = {}


class VirtualDisk:
    """
    Virtual Disk Simulator with:
    - Blocks
    - Files
    - Crash simulation (severity)
    - Journal
    - Stats history
    - Cache & read performance tracking
    """
    def __init__(self, name: str = "Disk", total_blocks: int = 256, block_size_kb: int = 4):
        self.name = name
        self.total_blocks = total_blocks
        self.block_size_kb = block_size_kb

        self.blocks: List[Block] = [Block(i) for i in range(total_blocks)]
        self.root: Directory = Directory()

        self.logs: List[str] = []
        self.stats_history: List[Dict] = []
        self.read_time_history: List[float] = []

        self.journal: List[Dict] = []  # list of operations
        self.crash_count: int = 0
        self.recovery_success_count: int = 0

        # simple cache: set of "hot" file names
        self.cache_files: set[str] = set()
        self.cache_hits: int = 0

    # ---------- logging & helpers ----------
    def _log(self, msg: str):
        ts = datetime.now().strftime("%H:%M:%S")
        line = f"[{ts}] {msg}"
        print(line)
        self.logs.append(line)

    def _record_journal(self, op_type: str, file_name: Optional[str] = None, size: int = 0):
        self.journal.append({
            "time": datetime.now(),
            "op": op_type,
            "file": file_name,
            "size": size
        })

    def get_free_block_ids(self) -> List[int]:
        return [b.id for b in self.blocks if (not b.used and not b.bad)]

    def get_used_block_ids(self) -> List[int]:
        return [b.id for b in self.blocks if b.used]

    def get_corrupted_block_ids(self) -> List[int]:
        return [b.id for b in self.blocks if b.corrupted]

    def get_bad_block_ids(self) -> List[int]:
        return [b.id for b in self.blocks if b.bad]

    # ---------- metrics ----------
    def fragmentation_ratio(self) -> float:
        if not self.root.files:
            return 0.0
        fragmented = sum(1 for f in self.root.files.values() if f.is_fragmented)
        return fragmented / len(self.root.files)

    def used_ratio(self) -> float:
        return len(self.get_used_block_ids()) / self.total_blocks

    def predict_failure_risk(self) -> str:
        """
        Simple heuristic "AI-style" risk prediction.
        """
        frag = self.fragmentation_ratio() * 100
        bad = len(self.get_bad_block_ids())
        stress = sum(f.read_count for f in self.root.files.values())

        score = frag * 0.5 + bad * 5 + stress * 0.1

        if score < 30:
            return "LOW"
        elif score < 60:
            return "MEDIUM"
        else:
            return "HIGH"

    def capture_stats(self):
        avg_read = (
            sum(self.read_time_history) / len(self.read_time_history)
            if self.read_time_history else 0.0
        )
        stat = {
            "time": datetime.now(),
            "fragmentation": self.fragmentation_ratio(),
            "used_ratio": self.used_ratio(),
            "files_count": len(self.root.files),
            "avg_read_time": avg_read,
            "crashes": self.crash_count,
            "recoveries": self.recovery_success_count,
        }
        self.stats_history.append(stat)

    # ---------- file operations ----------
    def create_file(self, name: str, size_blocks: int, file_type: str = "txt") -> bool:
        if name in self.root.files:
            self._log(f"ERROR: File '{name}' already exists.")
            return False

        free_blocks = self.get_free_block_ids()
        if len(free_blocks) < size_blocks:
            self._log(f"ERROR: Not enough free blocks to create file '{name}'.")
            return False

        vf = VirtualFile(name, size_blocks, file_type)
        self._record_journal("CREATE", name, size_blocks)

        # random fragmentation behavior
        make_fragmented = random.random() < 0.5

        if not make_fragmented:
            free_sorted = sorted(free_blocks)
            run = [free_sorted[0]]
            chosen = None
            for b in free_sorted[1:]:
                if b == run[-1] + 1:
                    run.append(b)
                    if len(run) == size_blocks:
                        chosen = run
                        break
                else:
                    run = [b]
            if chosen is None:
                make_fragmented = True
            else:
                block_ids = chosen

        if make_fragmented:
            block_ids = random.sample(free_blocks, size_blocks)

        vf.blocks = block_ids
        for bid in block_ids:
            blk = self.blocks[bid]
            blk.used = True
            blk.file_name = name

        # checksum already generated in VirtualFile init
        self.root.files[name] = vf
        self._log(
            f"Created file '{name}' ({size_blocks} blocks, type={file_type}, fragmented={vf.is_fragmented})."
        )
        self.capture_stats()
        return True

    def delete_file(self, name: str) -> bool:
        f = self.root.files.get(name)
        if not f:
            self._log(f"ERROR: File '{name}' not found to delete.")
            return False

        self._record_journal("DELETE", name, f.size_blocks)

        for bid in f.blocks:
            blk = self.blocks[bid]
            blk.used = False
            blk.file_name = None
            blk.corrupted = False
        del self.root.files[name]
        if name in self.cache_files:
            self.cache_files.remove(name)

        self._log(f"Deleted file '{name}'.")
        self.capture_stats()
        return True

    def read_file(self, name: str) -> float:
        f = self.root.files.get(name)
        if not f:
            self._log(f"ERROR: File '{name}' not found to read.")
            return 0.0

        f.last_access = datetime.now()
        f.read_count += 1

        base_per_block = 0.5   # ms
        frag_penalty = 0.3 if f.is_fragmented else 0.0
        cache_bonus = -0.3 if name in self.cache_files else 0.0

        if name in self.cache_files:
            self.cache_hits += 1

        read_time = f.size_blocks * max(0.1, (base_per_block + frag_penalty + cache_bonus))
        self._log(
            f"Read file '{name}' (blocks={f.size_blocks}, fragmented={f.is_fragmented}, "
            f"cached={name in self.cache_files}) -> {read_time:.2f} ms"
        )

        self.read_time_history.append(read_time)
        self.capture_stats()
        return read_time

    # ---------- crash simulation ----------
    def simulate_crash(self, severity: str = "medium") -> Dict:
        """
        severity: 'minor', 'medium', 'major', 'catastrophic'
        - corrupt some used blocks
        - mark some blocks as permanently bad (severe)
        """
        used = self.get_used_block_ids()
        if not used:
            self._log("Crash simulation: no used blocks on disk.")
            return {"corrupted": 0, "bad": 0}

        severity_map = {
            "minor": 0.05,
            "medium": 0.12,
            "major": 0.25,
            "catastrophic": 0.45
        }
        ratio = severity_map.get(severity, 0.12)

        total_to_affect = max(1, int(len(used) * ratio))
        chosen = random.sample(used, total_to_affect)

        corrupted_count = 0
        bad_count = 0

        for bid in chosen:
            blk = self.blocks[bid]
            # some blocks become permanently bad
            if random.random() < (0.2 if severity in ("major", "catastrophic") else 0.05):
                blk.bad = True
                blk.used = False
                blk.file_name = None
                blk.corrupted = False
                bad_count += 1
            else:
                blk.corrupted = True
                corrupted_count += 1

        self.crash_count += 1
        self._log(
            f"Simulated {severity} crash: logically corrupted={corrupted_count}, bad sectors={bad_count}."
        )
        self.capture_stats()
        return {"corrupted": corrupted_count, "bad": bad_count}

    def fix_corrupted_blocks(self) -> int:
        """
        Logical fixing: clears corrupted flag (bad sectors remain).
        """
        corrupted = self.get_corrupted_block_ids()
        for bid in corrupted:
            self.blocks[bid].corrupted = False
        self._log(f"Fixed {len(corrupted)} logically corrupted blocks.")
        self.capture_stats()
        return len(corrupted)

    def mark_block_bad(self, block_id: int):
        if 0 <= block_id < self.total_blocks:
            blk = self.blocks[block_id]
            blk.bad = True
            blk.used = False
            blk.file_name = None
            blk.corrupted = False
            self._log(f"Marked block {block_id} as permanent bad sector.")
            self.capture_stats()

    def get_timeline(self):
        return self.journal


class RecoveryEngine:
    """
    Recovery engine with:
    - Snapshots
    - Journal replay
    - Smart recovery wrapper
    """
    def __init__(self, disk: VirtualDisk):
        self.disk = disk
        self.snapshots: List[VirtualDisk] = []

    def take_snapshot(self) -> bool:
        snap = copy.deepcopy(self.disk)
        self.snapshots.append(snap)
        self.disk._log("Snapshot captured for recovery.")
        return True

    def restore_last_snapshot(self) -> bool:
        if not self.snapshots:
            self.disk._log("ERROR: No snapshots available to restore.")
            return False
        snap = self.snapshots[-1]
        self.disk.blocks = snap.blocks
        self.disk.root = snap.root
        self.disk.stats_history = snap.stats_history
        self.disk.read_time_history = snap.read_time_history
        self.disk.journal = snap.journal
        self.disk.cache_files = snap.cache_files
        self.disk.cache_hits = snap.cache_hits
        self.disk._log("Disk restored from last snapshot.")
        self.disk.recovery_success_count += 1
        self.disk.capture_stats()
        return True

    def replay_journal(self) -> Dict:
        """
        Rebuild disk from journal:
        - Clear current disk state
        - Reapply CREATE / DELETE in order
        """
        # delete all current files
        for fname in list(self.disk.root.files.keys()):
            self.disk.delete_file(fname)

        # reset blocks
        for blk in self.disk.blocks:
            if not blk.bad:
                blk.used = False
                blk.file_name = None
                blk.corrupted = False

        recreated = []
        for entry in self.disk.journal:
            if entry["op"] == "CREATE":
                name = entry["file"]
                size = entry["size"]
                if name and size > 0:
                    ok = self.disk.create_file(name, size)
                    if ok:
                        recreated.append(name)
            elif entry["op"] == "DELETE":
                name = entry["file"]
                if name:
                    self.disk.delete_file(name)

        self.disk._log(
            f"Journal replay completed. Recreated files: {recreated}"
        )
        self.disk.recovery_success_count += 1
        self.disk.capture_stats()
        return {"recreated_files": recreated}

    def smart_recovery(self) -> Dict:
        """
        Smart recovery strategy:
        1. Fix corrupted blocks logically
        2. Try journal replay if crash happened
        3. Use snapshot if available
        """
        report = {
            "fixed_corrupted": 0,
            "used_snapshot": False,
            "used_journal": False,
            "recreated_files": []
        }

        # 1. fix logical corruptions
        report["fixed_corrupted"] = self.disk.fix_corrupted_blocks()

        # 2. if crash count > 0 and journal has entries
        if self.disk.crash_count > 0 and self.disk.journal:
            jr = self.replay_journal()
            report["used_journal"] = True
            report["recreated_files"] = jr["recreated_files"]

        # 3. if still issues & snapshot exists, restore snapshot
        if self.disk.crash_count > 0 and self.snapshots:
            self.restore_last_snapshot()
            report["used_snapshot"] = True

        return report


class OptimizationEngine:
    """
    Handles defragmentation and cache building.
    """
    def __init__(self, disk: VirtualDisk):
        self.disk = disk

    def defragment(self) -> Dict:
        files = list(self.disk.root.files.values())
        files.sort(key=lambda f: f.name)

        # clear blocks (bad sectors remain bad)
        for blk in self.disk.blocks:
            if not blk.bad:
                blk.used = False
                blk.file_name = None
                blk.corrupted = False

        current = 0
        total_movement = 0

        for f in files:
            needed = f.size_blocks
            new_blocks: List[int] = []
            for _ in range(needed):
                # skip bad sectors
                while current < self.disk.total_blocks and self.disk.blocks[current].bad:
                    current += 1
                if current >= self.disk.total_blocks:
                    break
                blk = self.disk.blocks[current]
                if blk.used:
                    current += 1
                    continue
                new_blocks.append(current)
                blk.used = True
                blk.file_name = f.name
                current += 1

            total_movement += sum(
                abs(o - n)
                for o, n in zip(sorted(f.blocks), new_blocks)
            )
            f.blocks = new_blocks

        self.disk._log(
            f"Defragmentation completed. Total moved blocks: {total_movement} across {len(files)} files."
        )
        self.disk.capture_stats()
        return {"moved_blocks": total_movement, "files": len(files)}

    def build_cache(self, top_n: int = 3) -> Dict:
        """
        Mark top-n most read files as cached.
        """
        files = list(self.disk.root.files.values())
        files.sort(key=lambda f: f.read_count, reverse=True)
        cached = [f.name for f in files[:top_n] if f.read_count > 0]
        self.disk.cache_files = set(cached)
        self.disk._log(f"Cache rebuilt. Cached files: {cached}")
        self.disk.capture_stats()
        return {"cached_files": cached}

    def analyze_hot_cold(self) -> Dict:
        files = list(self.disk.root.files.values())
        files.sort(key=lambda f: f.read_count, reverse=True)
        hot = [f.name for f in files[:3]]
        cold = [f.name for f in files[-3:]] if len(files) >= 3 else []
        return {"hot": hot, "cold": cold}
