ObjC.import('CoreGraphics');
function run(argv) {
  const p = $.CGPointMake(parseFloat(argv[0]), parseFloat(argv[1]));
  const post = t => { const e = $.CGEventCreateMouseEvent(null, t, p, $.kCGMouseButtonLeft); $.CGEventPost($.kCGHIDEventTap, e); };
  post($.kCGEventMouseMoved); delay(0.2);
  post($.kCGEventLeftMouseDown); delay(0.08);
  post($.kCGEventLeftMouseUp);
  return 'clicked';
}
