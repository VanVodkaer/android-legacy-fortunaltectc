/* SPDX-License-Identifier: GPL-2.0-only
 * Unit testing the two pure accounting rules. No Binder devices or messages.
 */
#include <stdbool.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include "async_state.h"
int main(void)
{
    static const size_t capacities[]={65536,1040384,1048576,4194304};
    unsigned cases=0,notices=0;
    for(size_t i=0;i<sizeof(capacities)/sizeof(*capacities);i++) {
        size_t capacity=capacities[i];
        for(unsigned j=0;j<=8;j++){
            size_t avail=capacity/10-4+j;
            for(size_t count=48;count<=52;count++){
                for(size_t amount=capacity/4-2;amount<=capacity/4+2;amount++){
                    bool expected=(avail<capacity/10) && (count>50 || amount>capacity/4);
                    struct ctc_async_state state={false};
                    bool scan=ctc_async_needs_count(&state,capacity,avail);
                    if(scan!=(avail<capacity/10))return 1;
                    bool flag=scan && ctc_async_report(&state,capacity,count,amount);
                    if(flag!=expected || state.reported!=flag)return 2;
                    if(flag && ctc_async_needs_count(&state,capacity,avail))return 3;
                    if(ctc_async_needs_count(&state,capacity,capacity/10) || state.reported)return 4;
                    if(!ctc_async_needs_count(&state,capacity,0))return 5;
                    if(ctc_async_report(&state,capacity,count,amount)!=(count>50 || amount>capacity/4))return 6;
                    cases++;notices+=flag;
                }
            }
        }
    }
    printf("BINDER_ACCOUNT cases=%u flagged=%u reset=%u PASS\n",cases,notices,cases);
    return 0;
}

