.pragma library

function tilePitch(width, height) {
    // Keep the dashboard in view on 4:3 displays and reserve a footer for
    // keyboard navigation, including the full name of a truncated tile.
    return Math.max(64, Math.floor(Math.min(width / 7.85, height * .18, 205)))
}

// Work in tile units. Scan each four-column group in reading order.
function pack(items, rows) {
    const occupied = new Set(), tiles = []
    for (let i=0; i<items.length; ++i) {
        const item = items[i]
        const w = i===0 || i%3===1 ? 2 : 1
        const h = i===0 ? 2 : 1
        for (let slot=0; ; ++slot) {
            const x = Math.floor(slot/(4*rows))*4 + slot%4
            const y = Math.floor(slot/4)%rows
            if (x%4+w>4 || y+h>rows) continue
            const cells = []
            for (let dx=0;dx<w;dx++) for (let dy=0;dy<h;dy++) cells.push((x+dx)*rows+y+dy)
            if (cells.some(cell=>occupied.has(cell))) continue
            cells.forEach(cell=>occupied.add(cell))
            tiles.push({x,y,w,h,item})
            break
        }
    }
    return tiles
}

function neighbor(tiles,index,dx,dy) {
    const from=tiles[index]
    if (!from) return 0
    let best=index, score=Infinity
    tiles.forEach((to,i)=>{
        const x=to.x+to.w/2-from.x-from.w/2, y=to.y+to.h/2-from.y-from.h/2
        if (x*dx+y*dy < (dx?from.w+to.w:from.h+to.h)/2-.001) return
        const cross=Math.abs(dx?y:x)
        const overlap=cross < (dx?from.h+to.h:from.w+to.w)/2
        const distance=Math.abs(dx?x:y)+cross*.7+(overlap?0:10000)
        if (distance<score) { score=distance; best=i }
    })
    return best
}
