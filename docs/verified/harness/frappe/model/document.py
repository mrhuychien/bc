"""Stub frappe.model.document.Document — controller của app chỉ cần kế thừa được."""
class Document(dict):
    def __getattr__(self, k):
        try:
            return self[k]
        except KeyError:
            return None

    def __setattr__(self, k, v):
        # Như bản thật: gán doc.o = x thì doc.get("o") cũng ra x. Hàm bộ thử gắn thêm (get_doc_before_save): ở đối tượng.
        if callable(v):
            object.__setattr__(self, k, v)
        else:
            self[k] = v
