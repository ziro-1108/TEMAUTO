export const clone = value => JSON.parse(JSON.stringify(value))
export const clamp = (value, min, max) => Math.min(max, Math.max(min, value))
export function nextId(shapes, kind) {
  const prefix=kind==='hole'?'H':'W'
  let i=1
  while(shapes.some(s=>s.id===prefix+i))i++
  return prefix+i
}
export function bounds(shape) {
  if(shape.type==='ellipse')return [shape.cx-shape.rx,shape.cy-shape.ry,shape.cx+shape.rx,shape.cy+shape.ry]
  return [Math.min(...shape.points.map(p=>p[0])),Math.min(...shape.points.map(p=>p[1])),Math.max(...shape.points.map(p=>p[0])),Math.max(...shape.points.map(p=>p[1]))]
}
export function translated(shape, dx, dy, width, height) {
  const out=clone(shape),[x0,y0,x1,y1]=bounds(shape)
  dx=clamp(dx,-x0,width-x1);dy=clamp(dy,-y0,height-y1)
  if(out.type==='ellipse'){out.cx+=dx;out.cy+=dy}
  else out.points=out.points.map(([x,y])=>[x+dx,y+dy])
  return out
}
export function ellipseFrom(a,b,id) {
  return {id,kind:'hole',type:'ellipse',cx:(a[0]+b[0])/2,cy:(a[1]+b[1])/2,rx:Math.abs(a[0]-b[0])/2,ry:Math.abs(a[1]-b[1])/2}
}
