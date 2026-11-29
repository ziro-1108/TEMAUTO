import { createServer } from 'vite'
import config from '../vite.config.js'
const server=await createServer({...config,configFile:false,server:{...config.server,host:'127.0.0.1'}})
await server.listen()
server.printUrls()
