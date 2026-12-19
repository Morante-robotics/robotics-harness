ObjC.import('CoreGraphics');
function run(argv) {
  const list = ObjC.castRefToObject($.CGWindowListCopyWindowInfo($.kCGWindowListOptionOnScreenOnly | $.kCGWindowListExcludeDesktopElements, 0));
  const out = [];
  for (let i = 0; i < list.count; i++) {
    const w = list.objectAtIndex(i);
    const owner = ObjC.unwrap(w.objectForKey('kCGWindowOwnerName')) || '';
    if (owner.toLowerCase().includes(argv[0].toLowerCase())) {
      const b = ObjC.deepUnwrap(w.objectForKey('kCGWindowBounds'));
      out.push([ObjC.unwrap(w.objectForKey('kCGWindowNumber')), owner, ObjC.unwrap(w.objectForKey('kCGWindowName')) || '', b.Width, b.Height, ObjC.unwrap(w.objectForKey('kCGWindowLayer'))].join(' | '));
    }
  }
  return out.join('\n');
}
