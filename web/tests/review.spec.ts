import {test,expect} from '@playwright/test'
test('demo review',async({page})=>{
 await page.goto('/')
 await expect(page.getByText('Socket cap screw').first()).toBeVisible({timeout:10000})
 await page.waitForLoadState('networkidle');expect(await page.locator('.paper img').evaluateAll(imgs=>imgs.every(i=>(i as HTMLImageElement).naturalWidth>0))).toBeTruthy()
 await page.screenshot({path:'../.work/demo.png'})
 await page.getByRole('button',{name:'BOM',exact:true}).click()
 await page.getByText('Socket cap screw').first().click()
 await page.getByLabel('Qty',{exact:true}).fill('8')
 await page.getByText('Save correction').click()
 await page.reload()
 await page.getByText('History',{exact:true}).click()
 await expect(page.getByText(/Qty.*8/i)).toBeVisible()
})
