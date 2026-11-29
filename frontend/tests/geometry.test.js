import test from 'node:test'
import assert from 'node:assert/strict'
import { translated, ellipseFrom, nextId } from '../src/geometry.js'
test('dragging a hint preserves original-image geometry and clamps at the image edge',()=>{
  const s=ellipseFrom([10,20],[30,40],'H1')
  assert.deepEqual(translated(s,100,-100,80,60),{id:'H1',kind:'hole',type:'ellipse',cx:70,cy:10,rx:10,ry:10})
  assert.equal(s.cx,20)
})
test('moving wave points preserves shape, not merely its first point',()=>{
  const s={id:'W1',kind:'wave',type:'polyline',points:[[10,10],[20,25],[30,40]]}
  assert.deepEqual(translated(s,100,100,50,50).points,[[30,20],[40,35],[50,50]])
})
test('ids remain unique after deletions',()=>assert.equal(nextId([{id:'H1'},{id:'H3'}],'hole'),'H2'))
