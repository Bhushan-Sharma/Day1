"""Florist-specific logic: product selection, stock reactions, order wording."""
from __future__ import annotations

from typing import Any

from parsing import fmt_date, money
from playbook import Step, resolve_args
from workflows.base import BaseWorkflow, Work


class FloristWorkflow(BaseWorkflow):
    domain = "florist"
    node_name = "florist_ordering"
    identity_slots = ("customer_name", "customer_phone")
    identity_key = "customer"
    record_key = "order"
    profile_tool = "get_customer_details"
    profile_arg = "customer_id"
    conflict_invalidates = ("availability", "total")

    def make_handlers(self):
        return {"choose_product": self.choose_product}

    # ---- planning override: "what flowers do you have?" needs no product up front
    def plan(self, w: Work) -> None:
        if w.info_only and not w.slots.get("product") and not w.done and "_directive" not in w.results:
            if w.results.get("_listing_all") and w.results.get("products"):
                w.respond("product_list", options=self._options(w.results["products"]["products"]), query="")
            else:
                w.results.pop("products", None)
                step = self.playbook.step("search_products")
                w.current_step = step.id
                w.current_call = {"step": step.id, "tool": step.tool, "args": {}, "write": False, "phase": "read",
                                  "store": step.store, "extract": step.extract}
                w.next_action = "tool"
            return
        super().plan(w)

    # ---- select handler
    def choose_product(self, w: Work, step: Step) -> bool:
        found = w.results.get("products") or {}
        prods: list[dict] = found.get("products", [])
        query = w.slots.get("product", "")
        if w.info_only:
            w.respond("product_list", options=self._options(prods), query=query) if prods else w.respond("no_products", query=query)
            return True
        if not prods:
            self._drop_product(w)
            w.respond("no_products", query=query)
            return True
        chosen = next((p for p in prods if p["product_id"] == found.get("exact_match_id")), None)
        if chosen is None and len(prods) == 1:
            chosen = prods[0]
        if chosen is None:
            w.respond("product_choices", query=query, options=self._options(prods))
            return True
        if chosen["stock"] <= 0:
            self._drop_product(w)
            w.respond("out_of_stock", product=chosen["name"])
            return True
        w.results["product"] = chosen
        return False

    @staticmethod
    def _drop_product(w: Work) -> None:
        w.slots.pop("product", None)
        for k in ("products", "product", "availability", "total"):
            w.results.pop(k, None)

    @staticmethod
    def _options(prods: list[dict]) -> str:
        return "\n".join(
            f"- {p['name']} — {money(p['unit_price'])} each ({p['stock']} in stock)" for p in prods
        )

    # ---- tool-result reactions
    def after_tool(self, w: Work, step: Step, value: Any) -> None:
        if step.id == "search_products":
            w.results["_listing_all"] = bool(w.info_only and not w.slots.get("product"))
        elif step.id == "check_stock" and not value["available"]:
            stock, requested, name = value["stock"], value["requested"], value["product_name"]
            w.results.pop("availability", None)
            if stock <= 0:
                self._drop_product(w)
                w.results["_directive"] = {"kind": "out_of_stock", "data": {"product": name}}
            else:
                w.slots.pop("quantity", None)
                w.results.pop("total", None)
                w.results["_directive"] = {
                    "kind": "insufficient_stock", "data": {"product": name, "stock": stock, "requested": requested}
                }

    def conflict_note(self, err: dict) -> str:
        if err.get("details", {}).get("field") == "expected_total":
            return f"The price changed to {money(err['details'].get('current_total', 0))}, so I haven't placed the order yet."
        return err.get("message", "Stock changed while I was placing your order, so nothing was ordered.")

    # ---- confirmation wording
    def describe_pending(self, w: Work) -> str:
        p, t = w.results["product"], w.results["total"]
        c = w.results.get("customer") or {}
        return (
            f"- Item: {p['name']} × {w.slots['quantity']}\n"
            f"- Unit price: {money(t['unit_price'])}\n"
            f"- Subtotal: {money(t['subtotal'])}\n"
            f"- Delivery fee: {money(t['delivery_fee'])}\n"
            f"- **Total: {money(t['total'])}**\n"
            f"- Deliver to: {w.slots['delivery_address']}\n"
            f"- Delivery date: {fmt_date(w.slots['delivery_date'])}\n"
            f"- Customer: {c.get('name', w.slots.get('customer_name', ''))}"
        )

    def render(self, kind: str, data: dict, state: dict) -> str:
        if kind == "success":
            o = data.get("booking") or {}
            data = {
                **data, **o,
                "total": money(o["total"]) if o else "", "delivery_fee": money(o["delivery_fee"]) if o else "",
                "delivery_date": fmt_date(o["delivery_date"]) if o else "",
            }
        return super().render(kind, data, state)
