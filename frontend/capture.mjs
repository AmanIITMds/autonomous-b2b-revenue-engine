import {chromium} from 'playwright'
const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH})
try {
 const p=await browser.newPage({viewport:{width:1440,height:940}})
 await p.goto(process.env.E2E_URL)
 await p.getByText('Launch Demo Workspace').click()
 await p.getByText('Revenue Overview',{exact:true}).waitFor()
 for (const path of ['overview','intelligence','scoring','outbound','revenue','automation']) {
   if(path!=='overview')await p.goto(process.env.E2E_URL+'/'+path)
   await p.waitForLoadState('networkidle')
   await p.waitForTimeout(1000)
   await p.screenshot({path:'../docs/screens/'+path+'.png'})
 }
} finally { await browser.close() }
