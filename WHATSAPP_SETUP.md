# WhatsApp order notifications

The API sends best-effort WhatsApp notifications after the order is committed. Configure these values in the backend `.env` (never in Flutter):

- `WHATSAPP_ACCESS_TOKEN`: a Meta WhatsApp Cloud API access token with messaging permission.
- `WHATSAPP_PHONE_NUMBER_ID`: the sending business phone-number ID from Meta.
- `WHATSAPP_ADMIN_NUMBER`: admin recipient in international format, digits only (for example `919876543210`).
- `WHATSAPP_ADMIN_TEMPLATE`: approved template name with one body placeholder (`{{1}}`) for order, customer, items, total and delivery details.
- `WHATSAPP_CUSTOMER_TEMPLATE`: approved template name with two body placeholders (`{{1}}` order reference and `{{2}}` total.
- `WHATSAPP_TEMPLATE_LANGUAGE`: the language code used by the approved templates, default `en_US`.
- `WHATSAPP_GRAPH_API_VERSION`: Graph API version, default `v27.0`.

Create and get approval for both utility templates in WhatsApp Manager, then use their exact names and language here. The customer must have provided a WhatsApp-capable phone number and opted in to receive order updates. If WhatsApp is unconfigured or temporarily unavailable, checkout still succeeds and the app shows its order confirmation. Restart the backend after editing `.env`.

Suggested template bodies (mark them as utility templates and use these exact variable positions):

- Admin: `New Happy Cakes order received.\n{{1}}`
- Customer: `Your Happy Cakes order {{1}} has been placed successfully. Total: {{2}}. Thank you!`

The app asks the customer for WhatsApp consent at checkout; only an opted-in customer receives the customer template. Admin notifications are sent to the configured admin number.

Meta's Cloud API sends messages through `/{PHONE_NUMBER_ID}/messages`; see [Meta's WhatsApp Business Platform documentation](https://developers.facebook.com/documentation/business-messaging/whatsapp/overview/).
