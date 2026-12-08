"""Validation and atomic application of model-proposed path transitions."""
from collections import defaultdict

from cfqg.utils import normalize
from .search import problem_signature


def condition_key(data):
    return (data["kind"], normalize(data["text"]), tuple(sorted(set(data["source_refs"]))))


class FragmentContext:
    """Temporary reasoning state scoped to one logical delivery and audited per packet."""

    def __init__(self, delivery):
        self.logical_id = delivery.logical_id or delivery.id
        self.expected = set(delivery.refs)
        self.seen = []
        self.skipped = set()
        self.observations = []
        self.pending = defaultdict(list)
        self.unavailable = []

    def observe(self, delivery, draft, visible, trace):
        self.seen.extend(ref for ref in delivery.refs if ref not in self.seen)
        for note in draft.observations:
            if not set(note.refs) <= delivery.evidence_refs & visible:
                trace.reject("reasoning", "fragment observation cites unavailable evidence", delivery=delivery.id)
                continue
            record = note.model_dump()
            if record not in self.observations:
                self.observations.append(record)

    def defer(self, key, decision):
        record = decision.model_dump(mode="json")
        if record not in self.pending[key]:
            self.pending[key].append(record)

    def fail(self, delivery, reason):
        self.unavailable.append({"delivery_id": delivery.id, "refs": list(delivery.refs),
                                 "requests": [list(key) for key in delivery.requests], "reason": reason})

    def failure_for(self, key):
        return next((item["reason"] for item in self.unavailable if list(key) in item["requests"]), None)

    def record(self, delivery, remaining):
        unresolved = self.expected - set(self.seen) - self.skipped
        status = "partial" if remaining else "incomplete" if unresolved or self.unavailable else "complete"
        return {"logical_delivery_id": self.logical_id, "packet_id": delivery.id, "status": status,
                "observed_refs": list(self.seen), "undelivered_refs": sorted(unresolved),
                "observations": list(self.observations),
                "pending_decisions": [row for rows in self.pending.values() for row in rows],
                "unavailable_packets": list(self.unavailable)}


class ReasoningStore:
    def __init__(self, graph, pool, config, trace, claim):
        self.graph, self.pool, self.cfg, self.trace, self.claim = graph, pool, config, trace, claim
        self.commitments = {item["id"] for item in claim["commitments"]}
        self.conditions, self.condition_keys, self.paths, self.targets, self.target_keys = {}, {}, {}, {}, {}
        self.path_keys, self.open_paths = set(), set()
        self.children, self.node_to_paths = defaultdict(set), defaultdict(set)

    def condition_data(self, drafts, visible):
        entries = [draft.model_dump() for draft in drafts]
        if any(not item["source_refs"] or not set(item["source_refs"]) <= visible | self.commitments
               for item in entries):
            raise ValueError("condition requires visible source references")
        return entries

    def condition_ids(self, entries):
        ids = []
        for entry in entries:
            key = condition_key(entry)
            if key not in self.condition_keys:
                cond_id = f"C{len(self.conditions) + 1}"
                self.condition_keys[key] = cond_id
                self.conditions[cond_id] = dict(entry, id=cond_id)
            ids.append(self.condition_keys[key])
        return list(dict.fromkeys(ids))

    def grounded(self, draft, visible):
        if not draft.semantic_refs or not set(draft.semantic_refs) <= visible:
            raise ValueError("proposal cites nonexistent or invisible semantic references")
        if not draft.commitment_refs or not set(draft.commitment_refs) <= self.commitments:
            raise ValueError("proposal lacks a valid commitment")
        return self.condition_data(draft.added_conditions, visible)

    def plan_child(self, draft, visible, inherited, parent=None, op=None, step_keys=None):
        extra = self.grounded(draft, visible)
        action = self.graph.validate_action(draft.action, visible)
        independent = draft.independent_basis
        parent_refs = set(parent["semantic_refs"]) if parent else set()
        if independent and (op != "revise" or not draft.independent_basis_reason
                            or not set(draft.semantic_refs) - parent_refs
                            or normalize(draft.knowledge_basis) == normalize(parent["knowledge_basis"])):
            raise ValueError("independent revise requires a different basis and new semantic anchor")
        if draft.independent_basis_reason and not independent:
            raise ValueError("unexpected independent basis reason")
        conditions = extra if independent else inherited + extra
        key = (normalize(draft.missing), normalize(draft.expected_result), action.key,
               tuple(sorted(set(draft.semantic_refs))), tuple(sorted(set(draft.commitment_refs))),
               tuple(sorted({condition_key(item) for item in conditions})),
               normalize(draft.knowledge_basis), normalize(draft.alternative_access))
        if key in self.path_keys or (step_keys is not None and key in step_keys):
            raise ValueError("duplicate path")
        return draft, action, conditions, key, independent

    def commit_child(self, plan, parent=None, op=None):
        draft, action, conditions, key, independent = plan
        path_id = f"P{len(self.paths) + 1}"
        path = draft.model_dump(exclude={"added_conditions", "local_id", "action", "independent_basis"})
        path.update(id=path_id, parent_id=parent["id"] if parent and not independent else None,
                    lineage_id=parent["lineage_id"] if parent else path_id,
                    revision_origin=parent["id"] if op == "revise" else None,
                    version=1, condition_ids=self.condition_ids(conditions), status="open",
                    terminal_reason=None, pending_action=action, created_step=self.trace.step,
                    problem_signature=self.prospective_problem(plan, parent)["problem_signature"],
                    redirect_count=(parent["redirect_count"] + int(op == "revise")) if parent else 0,
                    progress_refs=list(parent["progress_refs"]) if parent and not independent else [])
        self.paths[path_id] = path
        self.open_paths.add(path_id)
        self.path_keys.add(key)
        self.reindex(path, set())
        if path["parent_id"]:
            self.children[path["parent_id"]].add(path_id)
        self.pool.request(path)
        return path_id

    def indexed_nodes(self, path):
        nodes = set()
        action = path["pending_action"]
        if action:
            nodes.add(action.node_id)
        for ref in path["semantic_refs"]:
            item = self.graph.lookup(ref)
            if ref in self.graph.nodes:
                nodes.add(ref)
            elif ref in self.graph.edges:
                nodes.add(item["tail"])
            else:
                nodes.add(item["node_id"])
        return nodes

    def reindex(self, path, previous):
        current = self.indexed_nodes(path)
        for node_id in previous - current:
            self.node_to_paths[node_id].remove(path["id"])
            if not self.node_to_paths[node_id]:
                del self.node_to_paths[node_id]
        for node_id in current - previous:
            self.node_to_paths[node_id].add(path["id"])

    def prospective_problem(self, plan, parent=None):
        draft, action, conditions, _, _ = plan
        return {"lineage_id": parent["lineage_id"] if parent else "",
                "missing": draft.missing, "problem_signature": problem_signature(
                    draft.missing, draft.expected_result, (condition_key(item) for item in conditions),
                    action, draft.knowledge_basis, draft.alternative_access)}

    def retry_problem(self, path, action):
        conditions = (condition_key(self.conditions[ref]) for ref in path["condition_ids"])
        return dict(path, problem_signature=problem_signature(
            path["missing"], path["expected_result"], conditions, action,
            path["knowledge_basis"], path["alternative_access"]))

    def plan_target(self, draft, visible, inherited=None, delivery=None):
        conditions = self.grounded(draft, visible)
        proposition = normalize(draft.proposition_schema)
        disclosed = [*self.claim["disclosed_information"],
                     *(item["text"] for item in self.claim["commitments"]),
                     self.claim["original_claim"]]
        if proposition in {normalize(text) for text in disclosed}:
            raise ValueError("target repeats a disclosed proposition")
        delivered_refs = (sorted(set(draft.semantic_refs) & set(delivery.refs))
                          if delivery and delivery.action_id else [])
        reported = draft.search_support
        carried_refs = (sorted(set(draft.semantic_refs) & set(delivery.carried_refs))
                        if delivery and delivery.action_id else [])
        if reported and (not reported.refs or not set(reported.refs) <= set(delivered_refs) | set(carried_refs)):
            raise ValueError("search support must cite actual delivered evidence also referenced by the target")
        attribution = {"delivered_refs": delivered_refs, "carried_refs": carried_refs, "search_support": reported.model_dump() if reported else None,
                       "delivery_id": delivery.id if delivery else None,
                       "result_id": delivery.result_id if delivery else None,
                       "reuse_type": delivery.reuse_type if delivery else None}
        return draft, (inherited or []) + conditions, attribution

    def commit_target(self, plan, origin, path_id=None):
        draft, conditions, attribution = plan
        refs = sorted(set(draft.semantic_refs))
        commitments = sorted(set(draft.commitment_refs))
        cond_ids = self.condition_ids(conditions)
        key = (normalize(draft.proposition_schema), tuple(refs), tuple(commitments),
               tuple(sorted(cond_ids)), draft.construction_mode, normalize(draft.knowledge_basis),
               normalize(draft.alternative_access))
        provenance = {"source_path_id": path_id, "origin": origin, "step": self.trace.step, **attribution}
        if key in self.target_keys:
            target = self.targets[self.target_keys[key]]
            if provenance not in target["provenance"]:
                target["provenance"].append(provenance)
            self.trace.event("target_merged", target=target)
            return target["id"]
        target_id = f"T{len(self.targets) + 1}"
        target = draft.model_dump(exclude={"added_conditions", "search_support"})
        target.update(id=target_id, semantic_refs=refs, commitment_refs=commitments,
                      condition_ids=cond_ids, source_path_id=path_id, origin=origin,
                      created_step=self.trace.step, provenance=[provenance])
        self.targets[target_id] = target
        self.target_keys[key] = target_id
        self.trace.event("target_added", target=target)
        return target_id

    def close(self, path, status, reason, **details):
        self.pool.remove(path)
        self.open_paths.discard(path["id"])
        previous = path["version"]
        anchors = self.indexed_nodes(path)
        path.update(status=status, terminal_reason=reason, version=previous + 1, pending_action=None)
        self.reindex(path, anchors)
        self.trace.event("path_transition", path_id=path["id"], from_version=previous,
                         version=path["version"], status=status, reason=reason,
                         condition_ids=path["condition_ids"], **details)

    def apply_decision(self, path, decision, delivery, visible, max_children, max_targets, available):
        op = decision.op
        children, targets, refs = decision.children, decision.targets, set(decision.matched_refs)
        if not refs <= delivery.evidence_refs & visible:
            raise ValueError("matched_refs must be from this delivery")
        if len(children) > max_children or len(targets) > max_targets:
            raise ValueError("reasoning step cap exceeded")
        if op in {"bind", "complete"} and not refs:
            raise ValueError("binding requires actual delivered structure")
        if op == "bind" and not children or op == "complete" and (children or not targets):
            raise ValueError("invalid bind/complete fields")
        if op == "revise" and (not children or targets
                               or path["redirect_count"] >= self.cfg.search.max_redirects_per_lineage):
            raise ValueError("invalid revise fields or redirects exhausted")
        if op in {"no_match", "suspend"} and (refs or children or targets or decision.added_conditions):
            raise ValueError("terminal/no_match decision cannot add progress or conditions")
        if op != "no_match" and decision.retry_action is not None:
            raise ValueError("retry_action only applies to no_match")
        inherited = [self.conditions[c] for c in path["condition_ids"]]
        if op == "no_match" and decision.retry_action:
            retry = self.graph.validate_action(decision.retry_action, visible)
            problem = self.retry_problem(path, retry)
            same_problem = problem["problem_signature"] == path["problem_signature"]
            if available(retry, problem, delivery.result_id if same_problem else None):
                self.pool.remove(path)
                anchors = self.indexed_nodes(path)
                path.update(version=path["version"] + 1, pending_action=retry,
                            problem_signature=problem["problem_signature"])
                self.reindex(path, anchors)
                self.pool.request(path)
                self.trace.event("path_transition", path_id=path["id"], version=path["version"],
                                 status="open", reason="no_match_retry", explanation=decision.explanation)
                return 0, 0
        if op == "defer":
            self.close(path, "suspended", "incomplete_reasoning", explanation=decision.explanation)
            return 0, 0
        if op in {"suspend", "no_match"}:
            self.close(path, "suspended", op, explanation=decision.explanation)
            return 0, 0

        inherited += self.condition_data(decision.added_conditions, visible)
        plans, keys = [], set()
        for child in children:
            plan = self.plan_child(child, visible, inherited, path, op, keys)
            keys.add(plan[3])
            child_problem = self.prospective_problem(plan, path)
            same_problem = child_problem["problem_signature"] == path["problem_signature"]
            if not available(plan[1], child_problem, delivery.result_id if same_problem else None):
                raise ValueError("child has no executable action or compatible result")
            if op == "bind" and not refs.intersection(child.semantic_refs):
                raise ValueError("bound child does not cite matched structure")
            plans.append(plan)
        for target in targets:
            if not refs.intersection(target.semantic_refs):
                raise ValueError("search-bound target does not cite matched structure")
        target_plans = [self.plan_target(target, visible, inherited, delivery) for target in targets]
        # All semantic/reference/cap checks complete before state is touched.
        if op in {"bind", "complete"}:
            path["progress_refs"] = list(dict.fromkeys([*path["progress_refs"], *sorted(refs)]))
        child_ids = [self.commit_child(plan, path, op) for plan in plans]
        origin = "revised" if path["redirect_count"] else "search_bound"
        target_ids = [self.commit_target(plan, origin, path["id"]) for plan in target_plans]
        reason = {"bind": "branched", "complete": "target_created", "revise": "redirected"}[op]
        self.close(path, "suspended" if op == "revise" else "completed", reason,
                   children=child_ids, targets=target_ids, explanation=decision.explanation)
        return len(plans), len(target_plans)

    def apply(self, draft, delivery, visible, available, *, path_proposals=True, failure=None,
              fragment=None):
        decisions = defaultdict(list)
        remaining_paths = self.cfg.search.max_new_paths_per_step
        remaining_targets = self.cfg.search.max_new_targets_per_step
        accepted, local_ids = [], set()
        if draft:
            for item in draft.continuations:
                key = (item.path_id, item.path_version)
                if key in delivery.requests:
                    decisions[key].append(item)
                else:
                    self.trace.reject("reasoning", "stale or unsolicited decision", request=key)
        for key in delivery.requests:
            if not self.pool.active(key):
                continue
            path = self.paths[key[0]]
            items = decisions[key]
            try:
                if not delivery.final_fragment and (not items or (
                        len(items) == 1 and items[0].op not in {"bind", "complete"})):
                    if items and fragment is not None:
                        if not set(items[0].matched_refs) <= delivery.evidence_refs & visible:
                            raise ValueError("deferred decision cites unavailable evidence")
                        self.condition_data(items[0].added_conditions, visible)
                        fragment.defer(key, items[0])
                    continue
                incomplete = failure or (fragment.failure_for(key) if fragment else None)
                if incomplete and (len(items) != 1 or items[0].op not in {"bind", "complete"}):
                    self.close(path, "suspended", incomplete)
                    continue
                if len(items) != 1:
                    raise ValueError("omitted or duplicated decision")
                decision = items[0]
                new_ids = [child.local_id for child in decision.children]
                if len(set(new_ids)) != len(new_ids) or set(new_ids) & local_ids:
                    raise ValueError("duplicate child local_id in response")
                n_paths, n_targets = self.apply_decision(
                    path, decision, delivery, visible, min(remaining_paths, self.cfg.search.max_children_per_parent),
                    remaining_targets, available)
                local_ids.update(new_ids)
                remaining_paths -= n_paths
                remaining_targets -= n_targets
                accepted.append({"path_id": key[0], "version": key[1], "op": decision.op})
            except ValueError as exc:
                self.trace.reject("reasoning", exc, request=key)
                if delivery.final_fragment:
                    self.close(path, "suspended", "invalid_or_missing_decision")
        if draft and not delivery.discover and (draft.new_paths or draft.direct_targets):
            self.trace.reject("reasoning", "discover proposals on a continuation-only delivery")
        if draft and delivery.discover:
            for child in draft.new_paths if path_proposals else ():
                try:
                    if not remaining_paths or child.local_id in local_ids:
                        raise ValueError("new path cap reached or duplicate local_id")
                    plan = self.plan_child(child, visible, [])
                    if not available(plan[1], self.prospective_problem(plan), None):
                        raise ValueError("new path has no action opportunity")
                    self.commit_child(plan)
                    local_ids.add(child.local_id)
                    remaining_paths -= 1
                except ValueError as exc:
                    self.trace.reject("reasoning", exc, local_id=child.local_id)
            for target in draft.direct_targets:
                if not remaining_targets:
                    self.trace.reject("reasoning", "target cap reached")
                    break
                if self.add_discovered_target(target, visible, delivery):
                    remaining_targets -= 1
        self.trace.event("reasoning_committed", **delivery.export(), accepted=accepted)
        return accepted

    def add_discovered_target(self, draft, visible, delivery):
        cited = bool(delivery.action_id and delivery.evidence_refs & set(draft.semantic_refs))
        return self.add_target(draft, visible, "semantic_context" if cited else "direct", delivery)

    def add_target(self, draft, visible, origin, delivery=None):
        try:
            return self.commit_target(self.plan_target(draft, visible, delivery=delivery), origin)
        except ValueError as exc:
            self.trace.reject("target", exc)
            return None

    def export(self):
        paths = [dict(path, pending_action=path["pending_action"].model_dump(mode="json")
                      if path["pending_action"] else None) for path in self.paths.values()]
        return {"paths": paths, "conditions": list(self.conditions.values()),
                "children": {k: sorted(v) for k, v in self.children.items()},
                "node_to_paths": {k: sorted(v) for k, v in self.node_to_paths.items()},
                "open_paths": sorted(self.open_paths)}
