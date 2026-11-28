# Photo location works on a laptop but not from a phone

## Error / Problem

Uploading a geotagged photo on my laptop filled in the latitude and longitude. The same photo uploaded from my phone did not.

The reading code was fine: a test JPEG with a GPS position returned exactly the right numbers, and a photo straight from the phone showed GPS in Windows' file properties.
The cause is the phone: Android's photo picker and iOS hand a website a copy of the photo with the location removed, and a website cannot ask for the permission that native apps use.
Photos that went through WhatsApp or a chat attachment lose it as well.

## Solution

-   Kept reading the location from the file when it is there (laptop, or Android "Files/Browse", or iPhone with Options > Location on).
-   When it is missing, the page now explains why and offers **Use my current location**.
-   Added **Take a photo**: it opens the camera and, since a browser capture carries no location, sets the coordinates from the phone's location at that moment.
-   If the person refuses the location permission, a clear message appears and the old coordinates stay.
-   Added **Remove photo** on the add-place page and on a place page (author, map owner and moderators), using the delete route the server already had.

### Result

I tested it on my phone: **Take a photo** fills in the position of the spot I am standing at.

### Lessons

-   "Works on my laptop" does not mean it works on a phone; the file a phone gives a browser is not the file in the gallery.
-   Other sites work around this with live GPS at the moment of the photo and a manual pin. Search for an address is the next useful addition.
-   The uploader of a photo on someone else's place cannot yet remove it from the page, because the API does not say who uploaded each photo. That needs one new field and a contract change.
