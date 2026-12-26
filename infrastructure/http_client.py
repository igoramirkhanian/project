from urllib.error import HTTPError
from urllib.request import HTTPRedirectHandler, build_opener


class RejectRedirectHandler(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise HTTPError(
            req.full_url,
            code,
            "HTTP redirects are disabled",
            headers,
            fp,
        )


def open_without_redirects(request, timeout):
    opener = build_opener(RejectRedirectHandler())
    return opener.open(request, timeout=timeout)
