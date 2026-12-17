# pilmoji is only needed by txt2img: keep it optional so players imaged
# without it (pre-anna_2025 installs) still boot — the emoji-less audio
# parcs never call txt2img
try:
    from pilmoji import Pilmoji
except ImportError:
    Pilmoji = None
from PIL import Image, ImageDraw, ImageFont
from ..module import Module
import os

# repo root (/opt/HPlayer2 on a player), from this file rather than sys.argv[0]: the font must
# be found however the process was started (the launcher, a desk script, pytest)
_REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

class ImGen(Module):
    def __init__(self, hplayer):
      super().__init__(hplayer, 'ImGen', 'yellow')

    def txt2img(self, text, encoding = None, suffix=''):

      if Pilmoji is None:
        self.log("pilmoji not installed: cannot render text to image (pip3 install pilmoji)")
        return None
      
      if encoding == 'UCS2':
        text = bytes.fromhex(text).decode('utf-16-be')
      
      width, height = 1920, 1080

      img = Image.new('RGB', (width, height), color = (0, 0, 0))
      d = ImageDraw.Draw(img)

      # Find appropriate Font size
      #
      # Measured with textbbox: font.getsize() / draw.textsize() were removed in Pillow 10, so
      # this raised on every uv-built player before drawing anything (hplayer2#t-124).
      # textbbox also measures a multi-line SMS as the block it is drawn as.
      img_fraction = 0.80 # portion of image width you want text width to be
      fontpath = os.path.join(_REPO, 'extra', 'OpenSansEmoji.ttf')
      fontsize = 1
      while fontsize < height:  # iterate until the text size is just larger than the criteria
        # (bounded: an empty or blank text never reaches it)
        # font = ImageFont.truetype('/usr/share/fonts/TTF/Roboto-Black.ttf', fontsize)
        # font = ImageFont.truetype(_REPO+'/extra/Symbola.ttf', fontsize)
        font = ImageFont.truetype(fontpath, fontsize)
        l, t, r, b = d.textbbox((0, 0), text, font=font)
        if r - l >= img_fraction*width or b - t > img_fraction*height: break
        fontsize += 1

      # font = ImageFont.truetype('/usr/share/fonts/noto/NotoColorEmoji.ttf', 109)

      # centre the ink, not the box from the origin (which carries the font's top bearing)
      pos = (int((width-(r-l))/2) - l, int((height-(b-t))/2) - t)
      d.text(pos, text, font=font, fill=(255,255,255))
      path = '/tmp/txt2img'+str(suffix)+'.png'
      img.save(path)
      return path
    
    
    def txt2img2(self, text, encoding = None, suffix=''):
      
      if encoding == 'UCS2':
        text = bytes.fromhex(text).decode('utf-16-be')
      
      width, height = 1920, 1080
      
      img = Image.new('RGB', (width, height), color = (0, 0, 0))
      # d = ImageDraw.Draw(img)
      d = Pilmoji(img);
      
      # Find appropriate Font size
      #
      img_fraction = 0.80 # portion of image width you want text width to be
      fontsize = 1
      while True:  # iterate until the text size is just larger than the criteria
        font = ImageFont.truetype('/usr/share/fonts/TTF/Roboto-Black.ttf', fontsize)
        # font = ImageFont.truetype('./extra/Symbola.ttf', fontsize)
        if d.getsize(text, font=font)[0] >= img_fraction*width or d.getsize(text, font=font)[1] > img_fraction*height: break
        fontsize += 1
      
      # font = ImageFont.truetype('/usr/share/fonts/noto/NotoColorEmoji.ttf', 109)
      
      
      
      w, h = d.getsize(text, font=font)
      pos = (int((width-w)/2), int((height-h)/2))
      d.text(pos, text, font=font, fill=(255,255,255), emoji_scale_factor=0.8, emoji_position_offset=(0,int(fontsize*0.3)))
      # d.text((int((width-w)/2), int((height-h)/2)), text, font=font, fill=(255,255,255))
      path = '/tmp/txt2img'+str(suffix)+'.png'
      img.save(path)
      return path