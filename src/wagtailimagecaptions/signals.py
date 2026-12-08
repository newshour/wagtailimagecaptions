import html
import re

from django.db.models.signals import pre_save
from django.dispatch import receiver
from django.utils.html import linebreaks, strip_tags
from django.utils.text import Truncator
from wagtail.images import get_image_model_string

from .services import parse_iptc

IMAGE_MODEL = get_image_model_string()


def caption_to_richtext(caption: str) -> str:
    """
    Converts an IPTC caption into safe RichTextField HTML.

    IPTC captions come from the image file and are untrusted, so all markup is
    removed and the text is escaped. Paragraph and line breaks from captions that
    contain HTML are kept as newlines, then rebuilt as <p> and <br /> tags.
    """
    # Keep the structure of HTML captions as newlines before removing the tags.
    text = re.sub(r"<br\s*/?>", "\n", caption, flags=re.IGNORECASE)
    text = re.sub(r"</(p|div)\s*>", "\n\n", text, flags=re.IGNORECASE)
    text = strip_tags(text)

    # strip_tags leaves entities like &amp; encoded, so decode them before escaping once.
    text = html.unescape(text).strip()

    if not text:
        return ""

    # Escapes the text and wraps it in <p> tags. Wagtail expects <br /> rather than <br>.
    return linebreaks(text, autoescape=True).replace("<br>", "<br />")


@receiver(pre_save, sender=IMAGE_MODEL)
def parse_image_meta(sender, **kwargs):
    """
    Parses image meta data from a tif or jpeg and populates the corresponding
    fields of the image model.
    """
    instance = kwargs["instance"]

    # If we have an ID, don't parse again.
    if instance.id is not None:
        return

    # If the file is not a tif or jpeg, don't parse.
    if not re.search(r"\.(tif|tiff|jpeg|jpg)$", instance.file.name, re.IGNORECASE):
        return

    meta_dict = parse_iptc(instance.file)

    # Add the meta data to the fields.
    if title := meta_dict.get("headline", ""):
        trimmed_title = Truncator(title.strip()).chars(255)
        instance.title = trimmed_title
        instance.alt = trimmed_title

    if credit := meta_dict.get("credit", ""):
        trimmed_credit = Truncator(credit.strip()).chars(255)
        instance.credit = trimmed_credit

    if caption := meta_dict.get("caption", ""):
        instance.caption = caption_to_richtext(caption)

    if byline := meta_dict.get("byline", ""):
        trimmed_byline = Truncator(byline.strip()).chars(255)
        instance.byline = trimmed_byline

    if instructions := meta_dict.get("instructions", ""):
        trimmed_instructions = Truncator(instructions.strip()).chars(255)
        instance.usage_terms = trimmed_instructions.strip()

    if copyright_notice := meta_dict.get("copyright_notice", ""):
        trimmed_copyright = Truncator(copyright_notice.strip()).chars(255)
        instance.copyright_notice = trimmed_copyright

    instance.iptc_data = meta_dict
