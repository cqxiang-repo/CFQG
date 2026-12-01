"""Terminal progress for replay, with no changes to model generation settings."""
from contextlib import contextmanager
import logging
from threading import Event, Thread
from time import monotonic


@contextmanager
def hide_unused_top_p_notice():
    logger = logging.getLogger("transformers.generation.configuration_utils")

    def keep(record):
        return not record.getMessage().startswith(
            "The following generation flags are not valid and may be ignored: ['top_p'].")

    logger.addFilter(keep)
    try:
        yield
    finally:
        logger.removeFilter(keep)


class ReplayProgress:
    def __init__(self, index, total, models, mock):
        self.prefix = f"[轨迹 {index}/{total}]"
        self.models, self.mock = models, mock
        self.waiting = None

    def note(self, message):
        print(f"{self.prefix} {message}", flush=True)

    def start_wait(self, activity):
        self.end_wait()
        self.note(f"开始{activity}")
        done = Event()
        started = monotonic()

        def heartbeat():
            while not done.wait(15):
                self.note(f"{activity}进行中，已等待 {monotonic() - started:.0f} 秒")

        worker = Thread(target=heartbeat, daemon=True)
        self.waiting = (done, worker, started)
        worker.start()

    def end_wait(self):
        if self.waiting is None:
            return 0.0
        done, worker, started = self.waiting
        done.set()
        worker.join()
        self.waiting = None
        return monotonic() - started

    def event(self, event_type, **data):
        if event_type == "fgd_started":
            self.start_wait(f"本地 FST 分析节点 {data['node_id']}")
        elif event_type == "local_inference" and data["stage"] == "fgd":
            self.end_wait()
            self.note(f"本地 FST 分析结束，用时 {data['elapsed_seconds']:.1f} 秒")
        elif event_type == "fgd_cache_hit":
            self.note(f"节点 {data['node_id']} 复用已有 FGD 结果")
        elif event_type == "fgd_fallback_needed":
            reason = {"ambiguous main frame": "主 Frame 有歧义", "no usable frame": "没有可用的 Frame"}
            self.note(f"{reason.get(data['reason'], '本地分析无法确认 Frame')}，转用 FGD fallback")
        elif event_type == "candidate_batch":
            count = len(data["candidates"])
            self.note(f"生成 {count} 个候选核对点，" + ("接下来检查可行性和分组" if count else "跳过 IFM"))
        elif event_type == "api_call_started":
            stage = data["stage"]
            label = {"decomposition": "FGD fallback（补充分解）", "family": "IFM（核对点可行性与分组）"}
            model = "Mock" if self.mock else self.models[stage]
            self.start_wait(f"{label.get(stage, stage)} 请求 {data['call_id']}，模型 {model}")
        elif event_type == "api_call_finished":
            elapsed = self.end_wait()
            result = "收到回复，等待校验" if data["status"] == "success" else "请求失败"
            self.note(f"请求 {data['call_id']} {result}，用时 {elapsed:.1f} 秒")
        elif event_type == "ifm_cache_hit":
            self.note("复用相同初始状态的 IFM 结果")
        elif event_type == "ifm_format_retry":
            self.note(f"IFM 请求 {data['rejected_call_id']} 的回复格式未通过校验。"
                      f"当前 Family 状态未更新，预算内重试一次。原因：{data['reason']}")
        elif event_type == "ifm_new_groups_split":
            self.note(f"按检验类型或事件范围拆分了 {len(data['splits'])} 个跨范围的新分组")
        elif event_type == "ifm_completed":
            usable = sum(item.potentially_checkable for item in data["evaluations"])
            self.note(f"IFM 校验通过，{usable}/{len(data['evaluations'])} 个候选可用于核对"
                      f"，观察到 {len(data['observed_family_ids'])} 个 Family")
