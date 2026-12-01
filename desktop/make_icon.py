from PIL import Image,ImageDraw
from pathlib import Path
size=256
im=Image.new("RGBA",(size,size),(0,0,0,0))
d=ImageDraw.Draw(im)
d.rounded_rectangle((8,8,248,248),radius=54,fill="#142435",outline="#dbae68",width=9)
d.line([(54,164),(128,61),(202,164)],fill="#e5bc7a",width=17)
d.line([(84,138),(172,138)],fill="#e5bc7a",width=14)
d.ellipse((116,181,140,205),fill="#e5bc7a")
im.save(Path(__file__).with_name("latula.ico"),sizes=[(16,16),(32,32),(48,48),(64,64),(128,128),(256,256)])
